"""Additional checks against the isolated SQL and document stores."""
import os
os.environ["SHRAMII_TEST"]="1"
from concurrent.futures import ThreadPoolExecutor
from backend.main import store, graph
from backend.language import retrieve
from psycopg.errors import ForeignKeyViolation


def run():
    store.reset()
    try:
        graph.invoke({"customer":999,"text":"1","transcript":[]},config={"run_name":"Invalid mock customer FK"})
    except ForeignKeyViolation:
        print("Real graph error verified locally: foreign key rejected customer 999.")
    else:
        raise AssertionError("Expected database error")
    assert retrieve("What is the inspection fee?")[0]=="The inspection fee is INR 249."
    print("Inspection fee retrieved from local facts.")
    with store.transaction() as db:
        db.execute("UPDATE technicians SET available=false WHERE id<>1")
    with ThreadPoolExecutor(max_workers=2) as pool:
        results=list(pool.map(lambda cid:store.book(cid,"move",{"problem":"leak","landmark":"Gate","slot":17}),[1,4]))
    assert sorted(r[0] for r in results)==["confirmed","full"],results
    print("Two competing moves for one available technician:",results)
    with store.transaction() as db:
        assert db.execute("SELECT count(*) AS n FROM final_schedule WHERE hour=17").fetchone()["n"]==1


if __name__=="__main__":
    run()
