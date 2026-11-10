import html
import io
import json
import os
from datetime import datetime, timezone

import qrcode
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, StreamingResponse
from web3 import Web3

ROOT = r"C:\Users\VIJAYA SAWANT\OneDrive\Desktop\HoneyChain"
load_dotenv(ROOT + r"\.env")

ARTIFACT = ROOT + r"\blockchain\artifacts\contracts\HoneyBatch.sol\HoneyBatch.json"
CONTRACT_ADDRESS = os.getenv("CONTRACT_ADDRESS")
PUBLIC_URL = os.getenv("PUBLIC_URL", "http://127.0.0.1:8000")
if not CONTRACT_ADDRESS:
    raise RuntimeError("Add CONTRACT_ADDRESS to the .env file")

w3 = Web3(Web3.HTTPProvider("http://127.0.0.1:8545"))
with open(ARTIFACT) as f:
    abi = json.load(f)["abi"]
contract = w3.eth.contract(address=Web3.to_checksum_address(CONTRACT_ADDRESS), abi=abi)

app = FastAPI(title="HoneyChain verification")

PAGE = """<!doctype html>
<html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>HoneyChain verification</title>
<style>
body{font-family:system-ui,sans-serif;max-width:480px;margin:20px auto;padding:0 16px;color:#222}
.card{border:1px solid #ddd;border-radius:12px;padding:16px;margin:12px 0}
.ok{color:#1a7f37} .bad{color:#b3261e} .note{font-size:13px;color:#666}
td{padding:4px 12px 4px 0;vertical-align:top}
</style></head><body>
<h1>HoneyChain</h1>
__BODY__
</body></html>"""


def read_batch(batch_id):
    b = contract.functions.getBatch(batch_id).call()
    if b[0] == "":
        return None
    h = contract.functions.getHealth(batch_id).call()
    health = None
    if h[3] != 0:
        health = {"condition": h[0], "confidence_pct": h[1],
                  "est_daily_gain_g": h[2], "recorded_at": h[3]}
    return {"batch_id": b[0], "beekeeper": b[1], "harvest_date": b[2],
            "quantity": b[3], "status": b[4], "health": health}


@app.get("/api/batch/{batch_id}")
def api_batch(batch_id: str):
    data = read_batch(batch_id)
    if data is None:
        raise HTTPException(404, "Batch not found")
    return data


@app.get("/verify/{batch_id}", response_class=HTMLResponse)
def verify(batch_id: str):
    e = html.escape   # contract text is untrusted, so always escape it
    d = read_batch(batch_id)
    if d is None:
        body = ("<div class='card'><h2 class='bad'>Batch not found</h2>"
                "<p>No record for <b>" + e(batch_id) + "</b> on the blockchain.</p></div>")
        return PAGE.replace("__BODY__", body)

    harvest = datetime.fromtimestamp(d["harvest_date"], timezone.utc).strftime("%d %b %Y")
    health_html = "<p class='note'>No AI health record has been stored for this batch yet.</p>"
    if d["health"]:
        h = d["health"]
        when = datetime.fromtimestamp(h["recorded_at"], timezone.utc).strftime("%d %b %Y %H:%M UTC")
        health_html = (
            "<p>Condition: <b>" + e(h["condition"]) + "</b> (" + str(h["confidence_pct"]) + "% confidence)</p>"
            "<p>Estimated daily gain: " + str(h["est_daily_gain_g"]) + " g/day</p>"
            "<p class='note'>Recorded " + when + ". Prototype estimate from a model trained on simulated data.</p>"
        )

    body = (
        "<div class='card'><h2 class='ok'>Batch found on the blockchain</h2><table>"
        "<tr><td>Batch ID</td><td><b>" + e(d["batch_id"]) + "</b></td></tr>"
        "<tr><td>Beekeeper</td><td>" + e(d["beekeeper"]) + "</td></tr>"
        "<tr><td>Harvest date</td><td>" + harvest + "</td></tr>"
        "<tr><td>Quantity</td><td>" + str(d["quantity"]) + "</td></tr>"
        "<tr><td>Status</td><td>" + e(d["status"]) + "</td></tr>"
        "</table></div>"
        "<div class='card'><h3>AI hive health</h3>" + health_html + "</div>"
    )
    return PAGE.replace("__BODY__", body)


@app.get("/qr/{batch_id}")
def qr(batch_id: str):
    if read_batch(batch_id) is None:
        raise HTTPException(404, "Batch not found")
    img = qrcode.make(PUBLIC_URL + "/verify/" + batch_id)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return StreamingResponse(buf, media_type="image/png")