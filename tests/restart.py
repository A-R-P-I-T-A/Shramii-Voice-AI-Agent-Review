"""Manage only an isolated server started by this test. Never reset the review desk."""
import os,sys,time,json,subprocess,uuid
from pathlib import Path
import httpx

url="http://127.0.0.1:8784"


def server():
    child=subprocess.Popen([sys.executable,"-m","backend.web"],
                env={**os.environ,"REPAIR_ACCEPTANCE":"1","LANGSMITH_TRACING":"false"},
                stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True)
    for _ in range(100):
        if child.poll() is not None:
            raise RuntimeError("Isolated app did not start")
        try:
            if httpx.get(url+"/state",timeout=2).is_success:
                return child
        except httpx.HTTPError:
            pass
        time.sleep(.3)
    child.terminate()
    raise TimeoutError


def send(path,payload):
    response=httpx.post(url+path,json=payload,headers={"Origin":url},timeout=.75)
    response.raise_for_status()
    return response.json()


def run():
    try:
        httpx.get(url+"/state",timeout=.7)
    except (httpx.ConnectError,httpx.ConnectTimeout):
        pass
    else:
        raise RuntimeError("Isolated port already in use")
    child=server()
    try:
        data=send("/reset",{"reset":True})
        for cid,text in [(1,"1"),(1,"okay"),(2,"2"),(3,"Burning smell from appliance")]:
            version=len(data["history"].get(str(cid),{}).get("transcript",[{}]))-1
            data=send("/reply",dict(customer=cid,text=text,id=str(uuid.uuid4()),version=version))
        assert data["history"]["1"]["status"]=="missing"
        assert data["history"]["3"]["human"]
        assert [x["event"] for x in data["standby"]]==["offer","accepted"]
        assert next(v for v in data["visits"] if v["customer"]==11)["status"]=="confirmed"
        report={"first_pid":child.pid}
    finally:
        child.terminate()
        child.wait(10)
    child=server()
    try:
        after=httpx.get(url+"/state",timeout=5).json()
        assert after==data
        report.update(second_pid=child.pid,identical=True,visits=after["visits"],standby=after["standby"],
                      history=after["history"],tickets=after["tickets"])
        Path("acceptance/restart.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf8")
        print("PASS: two server processes, identical SQL schedule, standby events, tickets, MongoDB IDs and transcripts.")
    finally:
        child.terminate()
        child.wait(10)


if __name__=="__main__":
    run()
