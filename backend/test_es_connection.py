"""Test ES connection trực tiếp."""
import os
from elasticsearch import Elasticsearch
import warnings
warnings.filterwarnings('ignore', message='Unverified HTTPS request')

es = Elasticsearch(
    ["https://127.0.0.1:9200"],
    basic_auth=("elastic", os.environ["ES_PASSWORD"]),
    verify_certs=False,
    ssl_show_warn=False,
    request_timeout=10
)

try:
    info = es.info()
    print(f"✅ ES connected: {info['version']['number']}")

    # Test search
    result = es.search(index="dauthaus_prod_526k_v2", body={"query": {"match_all": {}}, "size": 1})
    print(f"✅ Index accessible: {result['hits']['total']['value']:,} docs")
except Exception as e:
    print(f"❌ Connection failed: {e}")
