"""Controlled local deadline exercise. No Gemini or hosted tracing."""
import os,time
os.environ["LANGSMITH_TRACING"]="false"
os.environ["GOOGLE_API_KEY"]=""
from backend import web,language,store,reliability


def slow_provider(*args):
    time.sleep(4)
    raise TimeoutError


if __name__=="__main__":
    web.HOST="127.0.0.1:8782"
    store.schema="review_fault"
    store.logs=store.mongo[store.schema].conversations
    web.reset()
    language.provider=slow_provider
    reliability.limit=2
    web.ThreadingHTTPServer(("127.0.0.1",8782),web.Handler).serve_forever()
