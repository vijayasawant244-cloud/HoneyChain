const { ethers } = require("ethers");
const { provider, contract, predictHive } = require("./common");

async function main() {
  const owner = await provider.getSigner(0);
  const beekeeper = await provider.getSigner(1);
  const processor = await provider.getSigner(2);
  const distributor = await provider.getSigner(3);
  const lab = await provider.getSigner(4);
  const batchId = "H001";

  // the owner gives each test account its role: 1 Beekeeper, 2 Processor, 3 Distributor, 4 Lab
  const roleOf = { 1: beekeeper, 2: processor, 3: distributor, 4: lab };
  for (const [role, signer] of Object.entries(roleOf)) {
    await (await contract.connect(owner).assignRole(await signer.getAddress(), Number(role))).wait();
  }

  const existing = await contract.batches(batchId);
  if (existing[0] === "") {
    await (await contract.connect(beekeeper).createBatch(
      batchId, "Vijaya", "HIVE-1", "Nashik", 1723500000, 40)).wait();
  }

  const r = predictHive(33.0, 58.0);   // change these numbers to see a different result
  console.log("AI result:", r);
  await (await contract.connect(owner).setHealth(batchId, r.condition, r.confidencePct, r.gainGrams)).wait();

  const report = await contract.getLabReport(batchId);
  if (Number(report[3]) === 0) {
    // DEMO DATA: stands in for the hash of a real lab report file
    const reportHash = ethers.keccak256(ethers.toUtf8Bytes("DEMO lab report for " + batchId));
    await (await contract.connect(lab).recordLabReport(batchId, reportHash, true)).wait();
  }

  const batch = await contract.getBatch(batchId);
  if (batch[6] === "Harvested") {
    await (await contract.connect(processor).updateStatus(batchId, "Tested")).wait();
  }

  const final = await contract.getBatch(batchId);
  console.log("Batch status now:", final[6]);
}

main().catch((e) => { console.error(e); process.exit(1); });