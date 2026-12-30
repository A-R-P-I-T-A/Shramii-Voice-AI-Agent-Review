"""Read-only evidence check after tests.check, tests.live and browser runs."""
from pathlib import Path
import json
from dotenv import load_dotenv

load_dotenv()
from backend import store
from backend.language import Details

folder = Path("acceptance")


def read(name):
    return json.loads((folder / name).read_text(encoding="utf-8-sig"))


def run():
    samples = Path("submission/samples.jsonl").read_text(encoding="utf-8-sig").splitlines()
    assert len(samples) == 10
    for line in samples:
        Details.model_validate(json.loads(line)["output"])
    lab = read("test-lab.json")
    assert len(lab) == 8 and all(row["passed"] for row in lab)
    assert read("restart.json")["identical"]
    store.schema = "shramii_test"
    with store.transaction() as db:
        rows = db.execute((folder / "schedule.sql").read_text()).fetchall()
        assert len(rows) == 10
        counts = db.execute("SELECT count(*) AS n FROM call_responses").fetchone()
    docs = list(store.mongo[store.schema].conversations.find(
        {"human": True}, {"customer": 1, "reason": 1, "transcript": 1}))
    assert len(docs) == 3
    assert len({(r["technician"],r["hour"]) for r in rows}) == len(rows)
    result = dict(samples=len(samples), cases=len(lab), calls=counts["n"],
                  schedule=rows, handoffs=docs)
    (folder / "queries.json").write_text(json.dumps(result, indent=2, default=str, ensure_ascii=False), encoding="utf8")
    print("Validated 10 samples, 8 cases, restart, 10 schedule rows and 3 MongoDB handoffs")


if __name__ == "__main__":
    run()
