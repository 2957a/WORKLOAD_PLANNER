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

const annual = new Function(`
  const day=86400000, tasks=[], roots=[0], rowIds=[1], names=["А","Б"];
  const projectLines={1:5}, commonTasks=new Set([1]), executionRecords={}, capacityFor=()=>80;
  const stamp=t=>t;
  const rows=[["Переходящая",0,Date.UTC(2026,11,31),Date.UTC(2027,0,4),40]];
  ${code}
  return annualNeed;
`)();
assert.equal(annual(2026).plan, 8);
assert.equal(annual(2027).plan, 16);
assert.equal(annual(2027).groups.get(5).projects.size, 0);
assert.equal(annual(2027).required, 16 / (261 * 8));
assert.equal(annual(2027, { gross: 1972, vacation: 192, sick: 80 }).net, 1700);
assert.equal(annual(2028).people, 0);
