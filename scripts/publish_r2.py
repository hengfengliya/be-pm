#!/usr/bin/env python3
"""把 public/data/ 下的快照与翻译上传到 R2（数据唯一真源）。

环境变量：R2_ACCESS_KEY_ID / R2_SECRET_ACCESS_KEY
公链前缀：https://znzmoimg.froge-ai.com/bepm-data/
"""
import os
import sys
from pathlib import Path

import boto3
from botocore.config import Config

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "public" / "data"
ENDPOINT = "https://eb948869b345b06dd59e86bf89531019.r2.cloudflarestorage.com"
BUCKET = "znzmoimg"
PREFIX = "bepm-data/"


def client():
    return boto3.client(
        "s3", endpoint_url=ENDPOINT,
        aws_access_key_id=os.environ["R2_ACCESS_KEY_ID"],
        aws_secret_access_key=os.environ["R2_SECRET_ACCESS_KEY"],
        region_name="auto",
        config=Config(signature_version="s3v4",
                      request_checksum_calculation="when_required",
                      response_checksum_validation="when_required"))


def main():
    s3 = client()
    uploads = [("latest.json", "max-age=300"), ("translations.json", "max-age=300")]
    uploads += [(p.name, "max-age=86400") for p in sorted(DATA.glob("snapshot-*.json"))]
    for name, cache in uploads:
        path = DATA / name
        if not path.exists():
            print(f"skip {name}（不存在）", file=sys.stderr)
            continue
        key = f"{PREFIX}snapshots/{name}" if name.startswith("snapshot-") else f"{PREFIX}{name}"
        s3.put_object(Bucket=BUCKET, Key=key, Body=path.read_bytes(),
                      ContentType="application/json", CacheControl=cache)
        print(f"https://znzmoimg.froge-ai.com/{key}")


if __name__ == "__main__":
    main()
