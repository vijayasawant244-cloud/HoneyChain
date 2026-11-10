import json
import os

from dotenv import load_dotenv
from web3 import Web3


ROOT = r"C:\Users\VIJAYA SAWANT\OneDrive\Desktop\HoneyChain"
load_dotenv(ROOT + r"\.env")

ARTIFACT = ROOT + r"\blockchain\artifacts\contracts\HoneyBatch.sol\HoneyBatch.json"
CONTRACT_ADDRESS = os.getenv("CONTRACT_ADDRESS")
if not CONTRACT_ADDRESS:
    raise RuntimeError("Add CONTRACT_ADDRESS to the .env file")

w3 = Web3(Web3.HTTPProvider("http://127.0.0.1:8545"))
assert w3.is_connected(), "Local node is not running"

with open(ARTIFACT) as f:
    abi = json.load(f)["abi"]

contract = w3.eth.contract(address=Web3.to_checksum_address(CONTRACT_ADDRESS), abi=abi)
account = w3.eth.accounts[0]   # the owner: deployed the contract, writes AI results

def predict_hive(*args, **kwargs):
    raise RuntimeError("AI model is temporarily unavailable")


def send(call, sender=None, approved=False):
    if not approved:
        raise PermissionError(
            "Blockchain transaction blocked: user approval required."
        )

    tx = call.transact({"from": sender or account})
    receipt = w3.eth.wait_for_transaction_receipt(tx)

    return {
        "transaction_hash": tx.hex(),
        "block_number": receipt.blockNumber,
        "status": receipt.status
    }


def record_health(batch_id, hive_temp, hive_humidity, approved=False):
    result = predict_hive(hive_temp, hive_humidity)
    if not approved:
            return {
            "status": "pending_approval",
            "message": "Blockchain write requires explicit user approval.",
            "prediction": result
            }
    tx_result = send(
        contract.functions.setHealth(
            batch_id,
            result["condition"],
            int(round(result["confidence"] * 100)),
            int(round(result["est_daily_gain_kg"] * 1000)),
        ),
        approved=True
    )

    return {"status": "approved_and_recorded", "prediction": result, "transaction": tx_result}


if __name__ == "__main__":
    def confirm_action(description):
        print(f"\nBlockchain action: {description}")
        answer = input("Approve this transaction? (yes/no): ").strip().lower()
        return answer == "yes"

    batch_id = "HC100"
    beekeeper = w3.eth.accounts[1]

    if confirm_action("Assign Beekeeper role"):
        print(send(
            contract.functions.assignRole(beekeeper, 1),
            approved=True
        ))
    else:
        print("Role assignment cancelled.")

    if contract.functions.batches(batch_id).call()[0] == "":
        if confirm_action(f"Create batch {batch_id}"):
            print(send(
                contract.functions.createBatch(
                    batch_id, "Vijaya", 1723500000, 40
                ),
                sender=beekeeper,
                approved=True
            ))
        else:
            print("Batch creation cancelled.")

    if contract.functions.batches(batch_id).call()[0] != "":
        approved = confirm_action(f"Record AI health prediction for {batch_id}")

        result = record_health(batch_id, 22.0, 90.0, approved=approved)
        print("AI result:", result)