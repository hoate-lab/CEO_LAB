from storage import load_data, save_data


def success(**data):
    return {"ok": True, "data": data}


def failure(code, message):
    return {"ok": False, "error": {"code": code, "message": message}}


def find(records, record_id):
    return next((record for record in records if record["id"] == record_id), None)


def valid_text(value):
    return isinstance(value, str) and bool(value.strip())


def valid_amount(value):
    return type(value) is int and value >= 0


def next_id(records, prefix):
    used = {record["id"] for record in records}
    number = 1
    while f"{prefix}-{number:03d}" in used:
        number += 1
    return f"{prefix}-{number:03d}"


def get_company_budget(company_id: str) -> dict:
    """회사 이름과 가용 예산을 조회한다."""
    # TODO(Q1): 회사 ID로 검색해 회사명과 가용 예산을 조회한다.
    
    # 일단 데이터 로드
    data= load_data()
    
    # json 구조상 잘 들어가보자. 받은건 company_id 뿐. 

    for company in data["companies"]:
        
        if company_id == company['id']:
            # dict 출력이 필요하다. 

            # print( f"가용 예산 {company['available_budget']:,}원")
            return {
                "name": company['name'],
                "available_budget" : company['available_budget']
            }

    return "NOT_FOUND"
    
    # raise NotImplementedError("get_company_budget 구현 필요")


def calculate_budget(company_id: str, estimated_cost: int) -> dict:
    """예상 비용을 반영한 잔액과 집행 가능 여부를 계산한다."""
    # TODO(Q2): 예상 잔액과 집행 가능 여부를 계산하고 예산은 유지한다.

    #get_company_budget 함수를 쓰면 회사명과 잔액 나온다, 데이터 로드도 된다.  
    if get_company_budget(company_id) == "NOT_FOUND":
        # print("NOT_FOUND")
        return "NOT_FOUND"
    else:
        budget_now= get_company_budget(company_id)["available_budget"]

    if not valid_amount(estimated_cost):
        # print(f"INVALID_INPUT , 예산 {budget_now:,}원 유지")
        return "INVALID_INPUT"

    estimated_balance = budget_now - estimated_cost

    # if valid_amount(estimated_balance):
    #     print(f"예상 잔액 {estimated_balance:,}원, 집행 가능")
    # else :
    #     print(f"예상 잔액 {estimated_balance:,}원, 집행 불가")
    
    return {"estimated_balance" : estimated_balance,
            "possible" : valid_amount(estimated_balance) }

    # raise NotImplementedError("calculate_budget 구현 필요")


def create_task(company_id: str, title: str, priority: str) -> dict:
    """회사에 TODO 업무를 등록한다. 우선순위는 LOW, MEDIUM, HIGH다."""
    # TODO(Q3): 회사·제목·우선순위를 확인한 뒤 TODO 업무를 추가한다.
    data=load_data()

    if priority not in ["LOW", "MEDIUM", "HIGH"]:
        return "INVALID_INPUT"

    if get_company_budget(company_id) == "NOT_FOUND":
        # print("NOT_FOUND")
        return "NOT_FOUND"


    id_new = next_id(data["tasks"], "TASK")
    
    task_new= {
        "id": id_new,
        "company_id": company_id,
        "title": title,
        "status": "TODO",
        "priority": priority
    }
    
    data["tasks"].append(task_new)
    save_data(data)

    return task_new
    # raise NotImplementedError("create_task 구현 필요")


DOMAIN_TOOLS = (get_company_budget, calculate_budget, create_task)


# print(get_company_budget("COMP-001"))
# print(calculate_budget("COMP-001", 2000000))

# print(calculate_budget("COMP-001", 1500000))
# print(calculate_budget("COMP-001", 3500000))
# print(calculate_budget("COMP-001", -1000000))


# print(create_task("COMP-001", "시장조사", "HIGH"))
# print(create_task("COMP-001", "출시 준비", "MEDIUM"))
# print(create_task("COMP-999", "시장조사", "HIGH")	)
# print(create_task("COMP-001", "시장조사", "URGENT"))