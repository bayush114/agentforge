// A deterministic oracle for the frozen drain scenario. Executes only authored code.
const assert = require("node:assert/strict");
const { EventEmitter, once } = require("node:events");

async function observe(send) {
  const trace = [];
  const pipe = new EventEmitter();
  pipe.write = (packet) => {
    trace.push(`write:${packet}`);
    return false;
  };
  const sending = send(pipe, "sample").then(() => trace.push("confirm"));
  await new Promise((resolve) => setImmediate(resolve));
  const before = trace.slice();
  pipe.emit("drain");
  await sending;
  return [before, trace];
}

async function checkDrain() {
  const original = async (pipe, packet) => {
    if (!pipe.write(packet)) {
      await once(pipe, "drain");
      pipe.write(packet);
    }
  };
  const minimal = async (pipe, packet) => {
    if (!pipe.write(packet)) {
      await once(pipe, "drain");
    }
  };
  assert.deepEqual(await observe(original), [
    ["write:sample"],
    ["write:sample", "write:sample", "confirm"],
  ]);
  assert.deepEqual(await observe(minimal), [
    ["write:sample"],
    ["write:sample", "confirm"],
  ]);
  console.log("Reproduced duplicate write and verified the one-write, post-drain acknowledgment invariant.");
}

async function checkOutbox() {
  async function observe(flush) {
    const sent = [];
    const pending = ["older"];
    const db = {
      listPending: async () => [...pending],
      deletePending: async (acknowledged = [...pending]) => {
        for (const item of acknowledged) pending.splice(pending.indexOf(item), 1);
      },
    };
    const api = {
      upload: async (snapshot) => {
        sent.push(...snapshot);
        pending.push("edit-during-upload");
        return [...snapshot];
      },
    };
    await flush(db, api);
    return [sent, pending];
  }

  const rereadThenDelete = async (db, api) => {
    const snapshot = await db.listPending();
    await api.upload(snapshot);
    await db.listPending();
    await db.deletePending();
  };
  const deleteAcknowledged = async (db, api) => {
    const snapshot = await db.listPending();
    const acknowledged = await api.upload(snapshot);
    await db.deletePending(acknowledged);
  };
  assert.deepEqual(await observe(rereadThenDelete), [["older"], []]);
  assert.deepEqual(await observe(deleteAcknowledged), [["older"], ["edit-during-upload"]]);
  console.log("A second read still loses the concurrent edit. Deleting only acknowledged rows retains it.");
}

checkDrain().then(checkOutbox).catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
