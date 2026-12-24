import json
import threading

from search_flow import build_search_graph
from pathlib import Path

from langchain_core.tools import tool
from langchain_chroma import Chroma
from langchain_community.cross_encoders import HuggingFaceCrossEncoder
from langchain_community.document_loaders import PyPDFLoader
from langchain_community.retrievers import BM25Retriever
from langchain_openai import OpenAIEmbeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter

import chromadb  # Vector Database(Chroma) 클라이언트
from dotenv import load_dotenv  # .env 파일을 환경 변수로 읽는 함수
from langchain_openai import OpenAIEmbeddings  # 질문 임베딩 클래스
from rank_bm25 import BM25Okapi  # BM25 색인 클래스
from sentence_transformers import CrossEncoder  # 질문과 chunk를 한 쌍으로 읽는 모델 클래스

# import torch


DOCUMENTS = Path(__file__).resolve().parent / "documents"
EMBEDDING_MODEL = "text-embedding-3-small"
RERANK_MODEL = "BAAI/bge-reranker-v2-m3"
CHUNK_SIZE = 400  # 청크 최대 글자 수
CHUNK_OVERLAP = 80  # 이웃 청크와 겹치는 최대 글자 수

# device="cuda" if torch.cuda.is_available() else "cpu"
device="cpu"

load_dotenv()  # .env의 API 키를 환경 변수로 등록
embeddings = OpenAIEmbeddings(model=EMBEDDING_MODEL)  # 질문을 벡터로 바꾸는 모델

def load_chunks(directory=DOCUMENTS):
    """PDF 페이지를 청크로 나누고 출처·페이지·청크 ID를 붙인다."""
    # TODO(Q1): PDF를 페이지별로 읽고 청크를 나눈 뒤 source, page, chunk_id를 채운다.
    
    splitter = RecursiveCharacterTextSplitter(chunk_size=CHUNK_SIZE, chunk_overlap=CHUNK_OVERLAP)
    chunks=[]
    chunks_num=0
    for path in sorted(Path(directory).glob("*.pdf")):
        loader= PyPDFLoader(str(path))
        for page in loader.load():
            pagenumber= page.metadata["page"]+1
            for chunk in splitter.split_documents([page]):
                chunks_num+=1
                chunk.metadata ={
                    "source": path.name,
                    "page": pagenumber,
                    "chunk_id": f"{chunks_num}"
                }
                chunks.append(chunk)
    return chunks

# temp = load_chunks(DOCUMENTS)
# print(temp)

from kiwipiepy import Kiwi

kiwi = Kiwi()  # 형태소 분석기 (처음 한 번 모델을 불러온다)
KEEP_TAGS = {"NNG", "NNP", "NR", "VV", "VA", "XR", "SL", "SN", "SH"}  # 검색에 남기는 품사: 명사, 수사, 용언 어간, 어근, 외국어·숫자·한자
STOPWORDS = {"하", "되"}  # 거의 모든 글에 나오는 용언 어간

def keep(tokens) -> list[str]:  # 형태소 목록에서 검색에 쓸 단어만 남기는 함수
    return [t.form for t in tokens if t.tag in KEEP_TAGS and t.form not in STOPWORDS]  # 품사가 맞고 불용어가 아닌 것의 글자

def tokenize(text: str) -> list[str]:  # 글 하나를 단어 리스트로 나누는 함수
    return keep(kiwi.tokenize(text))  # 형태소 분석 뒤 단어만 남긴다

def build_index(directory=DOCUMENTS, embeddings=None):
    chunks = load_chunks(directory)
    ids = [doc.metadata["chunk_id"] for doc in chunks]
    vector = Chroma.from_documents(
        chunks, embedding=embeddings if embeddings is not None else OpenAIEmbeddings(model=EMBEDDING_MODEL),
        ids=ids, collection_name="course_v2",
    )
    keyword = BM25Retriever.from_documents(chunks, k=min(6, len(chunks)), preprocess_func=tokenize)
    return vector.as_retriever(search_kwargs={"k": min(6, len(chunks))}), keyword



def rrf(result_lists: list[list[dict]], k: int = 10, c: int = 60) -> list[dict]:  # 순위로 합치는 함수
    """ 두 순위를 RRF 방식으로 역순위 점수로 합치고 chunk id 기준 중복을 제거한다."""
    scores, items = {}, {}  # chunk_id별 RRF 점수와 결과 dict
    for results in result_lists:  # 결과 목록마다
        for rank, item in enumerate(results, start=1):  # 1위부터
            cid = item.metadata["chunk_id"]
            scores[cid] = scores.get(cid, 0) + 1 / (c + rank)  # 1/(c+순위)를 더한다
            items[cid] = item  # chunk_id로 결과 dict를 기억
    best = sorted(scores, key=scores.get, reverse=True)[:k]  # 합이 큰 순서로 k개
    return [items[cid] for cid in best]  # 결과 dict 리스트


def hybrid_search(query, vector, keyword):
    """두 순위를 역순위 점수로 합치고 청크 ID 기준 중복을 제거한다."""
    # TODO(Q2): 두 검색기의 결과를 청크 ID로 합치고 순위 점수가 높은 후보를 정렬한다.

    return rrf([vector.invoke(query), keyword.invoke(query)])
    # raise NotImplementedError('Q2 구현 필요')


def rerank(query: str, candidates: list[dict], reranker, top_n: int =5) -> list[dict]:
    """Cross-Encoder 점수로 재정렬하고 근거와 출처를 반환한다."""
    # TODO(Q3): 질문·청크 쌍을 점수화하고 text, source, page가 담긴 상위 근거를 반환한다.
    
    if not candidates: 
        return []
    
    scores= reranker.score([(query, c.page_content) for c in candidates])
    order = sorted( zip(scores, candidates), key=lambda pair: pair[0], reverse=True) # 높은순

    return [
        {
            "text": doc.page_content,
            "source": doc.metadata["source"],
            "page": doc.metadata["page"],
        }
        for _, doc in order[:top_n]
    ]
    # raise NotImplementedError('Q3 구현 필요')


def build_search_tool(review, directory=DOCUMENTS):
    @tool
    def search_documents(query: str) -> str:
        """프로젝트 PDF에서 정책, 규정, 공략 등의 근거와 페이지를 검색한다."""
        nonlocal index, ranker
        with lock:  # 병렬 첫 검색이 인덱스를 동시에 만들지 않도록 한다.
            if index is None:
                index = build_index(directory)
            if ranker is None:
                ranker = HuggingFaceCrossEncoder(
                    model_name=RERANK_MODEL, model_kwargs={"device": "cpu"}
                )
        vector, keyword = index

        def retrieve(question):
            return rerank(question, hybrid_search(question, vector, keyword), ranker)

        # TODO(Q4): build_search_graph(retrieve, review)를 만들고 invoke 결과의 result를 JSON으로 반환한다.
        # 입력 상태는 original=query, query=query, rewrites=0이다.
        graph= build_search_graph(retrieve, review)
        state= graph.invoke({"original" : query,
                             "query" : query,
                             "rewrites" : 0})
        return json.dumps(state["result"], ensure_ascii=False)
        # raise NotImplementedError("Q4 구현 필요")

    index = ranker = None
    lock = threading.Lock()
    return search_documents




# if __name__ == "__main__":
#     vector, keyword = build_index()
#     ranker = HuggingFaceCrossEncoder(model_name=RERANK_MODEL, model_kwargs={"device": "cpu"})
#     query = "첫 검증에서는 잠재 고객 몇 명을 인터뷰해야 해?"
#     for item in rerank(query, hybrid_search(query, vector, keyword), ranker):
#         print(item["source"], item["page"], item["text"][:80])