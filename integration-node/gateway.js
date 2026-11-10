
const express = require("express");
const crypto = require("crypto");
const { ethers } = require("ethers");
const { provider, contract, predictHive } = require("./common");

const router = express.Router();
router.use(express.json());

// ---- Gateway authentication ----
function keyOk(given) {
  const a = Buffer.from(String(given || ""));
  const b = Buffer.from(process.env.GATEWAY_KEY || "");

  return (
    b.length > 0 &&
    a.length === b.length &&
    crypto.timingSafeEqual(a, b)
  );
}

router.use((req, res, next) => {
  if (!process.env.GATEWAY_KEY) {
    return res.status(503).json({
      error: "GATEWAY_KEY is not set in .env"
    });
  }

  if (!keyOk(req.get("X-Gateway-Key"))) {
    return res.status(401).json({
      error: "Bad or missing gateway key"
    });
  }

  next();
});

// ---- Test account roles ----
const ACTOR_INDEX = {
  ADMIN: 0,
  BEEKEEPER: 1,
  PROCESSOR: 2,
  DISTRIBUTOR: 3,
  LAB: 4
};

const ROLE_NUMBER = {
  BEEKEEPER: 1,
  PROCESSOR: 2,
  DISTRIBUTOR: 3,
  LAB: 4
};

const CLAIM_ACCOUNT = 6;

const signerFor = (actor) =>
  provider.getSigner(ACTOR_INDEX[actor]);

// ---- Ensure blockchain roles ----
async function ensureRoles() {
  const owner = await signerFor("ADMIN");

  for (const [actor, role] of Object.entries(ROLE_NUMBER)) {
    const addr = await (await signerFor(actor)).getAddress();

    if (Number(await contract.roles(addr)) !== role) {
      await (
        await contract.connect(owner).assignRole(addr, role)
      ).wait();
    }
  }
}

// ---- Helpers ----
const ID_RE = /^[A-Za-z0-9-]{1,30}$/;

const isId = (s) =>
  typeof s === "string" && ID_RE.test(s);

const isText = (s, max) =>
  typeof s === "string" &&
  s.trim().length > 0 &&
  s.length <= max;

const bad = (res, msg) =>
  res.status(400).json({ error: msg });

function reasonOf(e) {
  return (
    (e && e.revert && e.revert.args && e.revert.args[0]) ||
    (e && e.reason) ||
    (e && e.shortMessage) ||
    "Transaction failed"
  );
}

function statusOf(reason) {
  if (/does not exist|not found/i.test(reason)) return 404;
  if (/already/i.test(reason)) return 409;
  if (/role|Only/i.test(reason)) return 403;
  return 400;
}

const handle = (fn) => async (req, res) => {
  try {
    await fn(req, res);
  } catch (e) {
    if (e && (e.revert || e.code === "CALL_EXCEPTION")) {
      const reason = reasonOf(e);
      return res.status(statusOf(reason)).json({
        error: reason
      });
    }

    console.error("gateway error:", e);

    res.status(500).json({
      error: "Gateway error"
    });
  }
};

// ---- Admin batch approval workflow ----
// Demo storage: pending requests are lost if Node restarts.
const pendingBatches = new Map();

function generateBatchId() {
  return (
    "HONEY-" +
    Date.now().toString(36).toUpperCase() +
    "-" +
    crypto.randomBytes(2).toString("hex").toUpperCase()
  );
}

function validDate(value) {
  if (
    typeof value !== "string" ||
    !/^\d{4}-\d{2}-\d{2}$/.test(value)
  ) {
    return false;
  }

  const date = new Date(value + "T00:00:00Z");

  return (
    !Number.isNaN(date.getTime()) &&
    date.toISOString().slice(0, 10) === value
  );
}

// ---- Jar secret generation ----
const ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789";

function makeSecret() {
  let s = "";

  for (let i = 0; i < 12; i++) {
    s += ALPHABET[crypto.randomInt(ALPHABET.length)];

    if (i % 4 === 3 && i < 11) {
      s += "-";
    }
  }

  return s;
}

// =====================================================
// BASIC ENDPOINTS
// =====================================================

router.get("/ping", handle(async (req, res) => {
  res.json({
    ok: true,
    contract: await contract.getAddress(),
    block: await provider.getBlockNumber()
  });
}));

router.post("/predict", handle(async (req, res) => {
  const { hiveTemp, hiveHumidity } = req.body || {};

  if (
    !Number.isFinite(hiveTemp) ||
    !Number.isFinite(hiveHumidity)
  ) {
    return bad(
      res,
      "hiveTemp and hiveHumidity must be numbers"
    );
  }

  if (
    hiveTemp < -20 ||
    hiveTemp > 80 ||
    hiveHumidity < 0 ||
    hiveHumidity > 100
  ) {
    return bad(res, "Values out of range");
  }

  const r = predictHive(hiveTemp, hiveHumidity);

  res.json({
    condition: r.condition,
    confidencePct: r.confidencePct,
    gainGrams: r.gainGrams
  });
}));

// =====================================================
// STEP 1-3: CREATE BATCH REQUEST AND PREPARE PREVIEW
// No blockchain transaction at this stage.
// =====================================================

router.post("/batches", handle(async (req, res) => {
  const {
    beekeeperName,
    hiveId,
    location,
    harvestDate,
    quantity,
    jarSizeGrams,
    jarCount
  } = req.body || {};

  if (!isText(beekeeperName, 60)) {
    return bad(
      res,
      "beekeeperName required (up to 60 characters)"
    );
  }

  if (!isId(hiveId)) {
    return bad(res, "Invalid Hive ID");
  }

  if (!isText(location, 60)) {
    return bad(
      res,
      "Location required (up to 60 characters)"
    );
  }

  if (!validDate(harvestDate)) {
    return bad(
      res,
      "harvestDate must be a valid YYYY-MM-DD date"
    );
  }

  if (
    !Number.isInteger(quantity) ||
    quantity < 1 ||
    quantity > 100000
  ) {
    return bad(
      res,
      "quantity must be a whole number from 1 to 100000"
    );
  }

    if (
    !Number.isInteger(jarSizeGrams) ||
    jarSizeGrams < 1 ||
    jarSizeGrams > 5000
  ) {
    return bad(res, "jarSizeGrams must be between 1 and 5000");
  }

  if (
    !Number.isInteger(jarCount) ||
    jarCount < 1 ||
    jarCount > 100
  ) {
    return bad(res, "jarCount must be between 1 and 100");
  }

  if (jarSizeGrams * jarCount > quantity * 1000) {
    return bad(res, "Total jar weight cannot exceed batch quantity");
  }

  const batchId = generateBatchId();

  const existing = await contract.batches(batchId);

  if (existing[0] !== "") {
    return res.status(409).json({
      error: "Batch ID already exists"
    });
  }

  const batch = {
    batchId,
    beekeeperName: beekeeperName.trim(),
    hiveId,
    location: location.trim(),
    harvestDate,
    quantity,
    status: "PENDING_APPROVAL",
    jarSizeGrams,
    jarCount,
    createdAt: new Date().toISOString()
  };

  pendingBatches.set(batchId, batch);

  res.status(202).json({
    message: "Batch is waiting for Admin approval",
    approvalRequired: true,
    preview: batch,
    actions: ["APPROVE", "REJECT"]
  });
}));

// =====================================================
// STEP 4: ADMIN PANEL - GET ALL PENDING BATCHES
// =====================================================

router.get("/batches/pending", handle(async (req, res) => {
  const batches = Array.from(pendingBatches.values());

  res.json({
    total: batches.length,
    batches
  });
}));

// =====================================================
// STEP 5: ADMIN APPROVES - EXECUTE BLOCKCHAIN TRANSACTION
// =====================================================


// =====================================================
// STEP 5: ADMIN APPROVES - CREATE BATCH AND REGISTER JARS
// =====================================================

router.post("/batches/:id/approve", handle(async (req, res) => {
  const id = req.params.id;

  if (!isId(id)) {
    return bad(res, "Invalid batch ID");
  }

  const batch = pendingBatches.get(id);

  if (!batch) {
    return res.status(404).json({
      error: "Pending batch not found"
    });
  }

  const batchAlreadyCreated =
    batch.status === "BATCH_CREATED_JAR_REGISTRATION_FAILED";

  if (
    batch.status !== "PENDING_APPROVAL" &&
    !batchAlreadyCreated
  ) {
    return res.status(409).json({
      error: "Batch is already being processed or completed"
    });
  }

  batch.status = "APPROVING";

  try {
    await ensureRoles();

    // Create batch only once.
    if (!batchAlreadyCreated) {
      const ts = Math.floor(
        Date.parse(batch.harvestDate + "T00:00:00Z") / 1000
      );

      const signer = await signerFor("BEEKEEPER");

      const tx = await contract.connect(signer).createBatch(
        batch.batchId,
        batch.beekeeperName,
        batch.hiveId,
        batch.location,
        ts,
        batch.quantity
      );

      const receipt = await tx.wait();

      if (!receipt || receipt.status !== 1) {
        throw new Error("Batch blockchain transaction failed");
      }

      batch.txHash = tx.hash;
      batch.blockNumber = receipt.blockNumber;
      batch.status = "BATCH_CREATED_JAR_REGISTRATION_FAILED";
    }

    // Generate codes once and preserve them for safe retry.
    if (!batch.jarCodes) {
      batch.jarCodes = Array.from(
        { length: batch.jarCount },
        makeSecret
      );

      batch.jarHashes = batch.jarCodes.map((code) =>
        ethers.keccak256(ethers.toUtf8Bytes(code))
      );
    }

    // Register all jar hashes on blockchain.
    const jarTx = await contract
      .connect(await signerFor("BEEKEEPER"))
      .registerJars(batch.batchId, batch.jarHashes);

    const jarReceipt = await jarTx.wait();

    if (!jarReceipt || jarReceipt.status !== 1) {
      throw new Error("Jar registration transaction failed");
    }

    batch.status = "APPROVED_AND_CREATED";
    batch.jarRegistrationTxHash = jarTx.hash;

    const response = {
      message: "Batch created and jars registered successfully",
      batchId: batch.batchId,
      status: "SUCCESS",
      txHash: batch.txHash,
      blockNumber: batch.blockNumber,
      jarRegistrationTxHash: jarTx.hash,
      jarCount: batch.jarCount,
      jarSizeGrams: batch.jarSizeGrams,
      jarCodes: batch.jarCodes
    };

    pendingBatches.delete(id);

    res.json(response);

  } catch (error) {
    if (batch.status === "APPROVING") {
      batch.status = batch.txHash
        ? "BATCH_CREATED_JAR_REGISTRATION_FAILED"
        : "PENDING_APPROVAL";
    }

    throw error;
  }
}));


// =====================================================
// ADMIN REJECTS BATCH - NO BLOCKCHAIN TRANSACTION
// =====================================================

router.post("/batches/:id/reject", handle(async (req, res) => {
  const id = req.params.id;

  if (!isId(id)) {
    return bad(res, "Invalid batch ID");
  }

  const batch = pendingBatches.get(id);

  if (!batch) {
    return res.status(404).json({
      error: "Pending batch not found"
    });
  }

  if (batch.status !== "PENDING_APPROVAL") {
    return res.status(409).json({
      error: "Batch cannot be rejected now"
    });
  }

  pendingBatches.delete(id);

  res.json({
    message: "Batch creation request rejected",
    batchId: id,
    status: "REJECTED",
    blockchainTransaction: false
  });
}));

// =====================================================
// HEALTH DATA
// =====================================================

router.post("/batches/:id/health", handle(async (req, res) => {
  const id = req.params.id;

  const {
    condition,
    confidencePct,
    gainGrams
  } = req.body || {};

  if (!isId(id)) {
    return bad(res, "Invalid batch ID");
  }

  if (!["ideal", "non_ideal"].includes(condition)) {
    return bad(res, "condition must be ideal or non_ideal");
  }

  if (
    !Number.isInteger(confidencePct) ||
    confidencePct < 0 ||
    confidencePct > 100
  ) {
    return bad(
      res,
      "confidencePct must be a whole number 0-100"
    );
  }

  if (
    !Number.isInteger(gainGrams) ||
    gainGrams < 0 ||
    gainGrams > 100000
  ) {
    return bad(
      res,
      "gainGrams must be a whole number of grams"
    );
  }

  await ensureRoles();

  const tx = await contract
    .connect(await signerFor("ADMIN"))
    .setHealth(id, condition, confidencePct, gainGrams);

  await tx.wait();

  res.json({
    batchId: id,
    txHash: tx.hash
  });
}));

// =====================================================
// LAB REPORT
// =====================================================

router.post("/batches/:id/lab-report", handle(async (req, res) => {
  const id = req.params.id;

  const { reportHash, passed } = req.body || {};

  if (!isId(id)) {
    return bad(res, "Invalid batch ID");
  }

  if (!ethers.isHexString(reportHash, 32)) {
    return bad(
      res,
      "reportHash must be 0x followed by 64 hex characters"
    );
  }

  if (typeof passed !== "boolean") {
    return bad(res, "passed must be true or false");
  }

  await ensureRoles();

  const tx = await contract
    .connect(await signerFor("LAB"))
    .recordLabReport(id, reportHash, passed);

  await tx.wait();

  res.status(201).json({
    batchId: id,
    txHash: tx.hash
  });
}));

// =====================================================
// BATCH STATUS
// =====================================================

router.post("/batches/:id/status", handle(async (req, res) => {
  const id = req.params.id;
  const { status } = req.body || {};

  if (!isId(id)) {
    return bad(res, "Invalid batch ID");
  }

  const actor =
    status === "Tested"
      ? "PROCESSOR"
      : status === "Shipped"
        ? "DISTRIBUTOR"
        : null;

  if (!actor) {
    return bad(res, "status must be Tested or Shipped");
  }

  await ensureRoles();

  const tx = await contract
    .connect(await signerFor(actor))
    .updateStatus(id, status);

  await tx.wait();

  res.json({
    batchId: id,
    status,
    txHash: tx.hash
  });
}));

// =====================================================
// REGISTER JARS
// =====================================================

router.post("/batches/:id/jars", handle(async (req, res) => {
  const id = req.params.id;
  const count = req.body && req.body.count;

  if (!isId(id)) {
    return bad(res, "Invalid batch ID");
  }

  if (
    !Number.isInteger(count) ||
    count < 1 ||
    count > 100
  ) {
    return bad(
      res,
      "count must be a whole number from 1 to 100"
    );
  }

  const secrets = Array.from(
    { length: count },
    makeSecret
  );

  const hashes = secrets.map((s) =>
    ethers.keccak256(ethers.toUtf8Bytes(s))
  );

  await ensureRoles();

  const tx = await contract
    .connect(await signerFor("BEEKEEPER"))
    .registerJars(id, hashes);

  await tx.wait();

  res.status(201).json({
    batchId: id,
    codes: secrets
  });
}));

// =====================================================
// VERIFY JAR CODE
// =====================================================

router.post("/check-code", handle(async (req, res) => {
  const { batchId, code } = req.body || {};

  if (
    !isId(batchId) ||
    typeof code !== "string" ||
    code.trim().length < 1 ||
    code.length > 40
  ) {
    return bad(
      res,
      "batchId and code required"
    );
  }

  const secret = code.trim().toUpperCase();

  let [
    registered,
    claimed,
    claimedAt,
    codeBatch
  ] = await contract.getJarStatus(secret);

  if (!registered) {
    return res.json({ result: "NOT_FOUND" });
  }

  if (codeBatch !== batchId) {
    return res.json({ result: "OTHER_BATCH" });
  }

  if (!claimed) {
    try {
      const relayer = await provider.getSigner(CLAIM_ACCOUNT);

      await (
        await contract.connect(relayer).claimJar(secret)
      ).wait();

      return res.json({ result: "FIRST_USE" });

    } catch (e) {
      [
        registered,
        claimed,
        claimedAt
      ] = await contract.getJarStatus(secret);

      if (!claimed) {
        throw e;
      }
    }
  }

  res.json({
    result: "ALREADY_USED",
    usedOn: new Date(
      Number(claimedAt) * 1000
    ).toISOString().slice(0, 10)
  });
}));

module.exports = router;
