const assert = require("node:assert/strict");
const fs = require("node:fs");
const code = fs.readFileSync(__dirname + "/staffing.js", "utf8");
const { staffing, fteText } = new Function(
  code + "\nreturn {staffing,fteText}",
)();
const example = staffing(9721.125, 4951, 620, 480, 200, 2 + 26.75 / 60, 3);
assert.equal(fteText(example.net), "2 754,58");
assert.equal(fteText(example.required), "3,53");
assert.equal(example.people, 4);
assert.equal(fteText(-example.balance), "0,53");
assert.equal(staffing(40.00000000001, 40, 5, 0, 0, 0, 1).people, 1);
assert.equal(staffing(0, 40, 5, 0, 0, 0, 1).people, 0);
assert.throws(() => staffing(20, 40, 5, 0, 0, 8, 1));
assert.throws(() => staffing(20, 0, 0, 0, 0, 0, 1));
assert.throws(() => staffing(20, 40, 5, -1, 0, 0, 1));
console.log("Staffing OK");
