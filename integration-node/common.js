const path = require("path");
const fs = require("fs");
const { ethers } = require("ethers");

const ROOT = "C:\\Users\\VIJAYA SAWANT\\OneDrive\\Desktop\\HoneyChain";
require("dotenv").config({ path: path.join(ROOT, ".env") });

const ARTIFACT = path.join(ROOT, "blockchain", "artifacts", "contracts", "HoneyBatch.sol", "HoneyBatch.json");
const address = process.env.CONTRACT_ADDRESS;
if (!address) throw new Error("Add CONTRACT_ADDRESS to the .env file");

const abi = JSON.parse(fs.readFileSync(ARTIFACT, "utf8")).abi;
const provider = new ethers.JsonRpcProvider("http://127.0.0.1:8545");
const contract = new ethers.Contract(address, abi, provider);

const tree = JSON.parse(fs.readFileSync(path.join(__dirname, "condition_tree.json"), "utf8"));
const GAIN_GRAMS = { ideal: 322, non_ideal: 171 };   // average daily gain per condition from our analysis

function predictHive(hiveTemp, hiveHumidity) {
  const x = [hiveTemp, hiveHumidity];
  let i = 0;
  while (tree.nodes[i].left !== -1) {
    const n = tree.nodes[i];
    i = x[n.feature] <= n.threshold ? n.left : n.right;
  }
  const v = tree.nodes[i].value;
  const pNon = v[1] / (v[0] + v[1]);
  const condition = pNon >= 0.5 ? "non_ideal" : "ideal";
  const confidencePct = Math.round(Math.max(pNon, 1 - pNon) * 100);
  return { condition, confidencePct, gainGrams: GAIN_GRAMS[condition] };
}

module.exports = { provider, contract, predictHive };