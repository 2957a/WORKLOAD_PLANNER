const assert = require("node:assert/strict");
const fs = require("node:fs");
const source = fs.readFileSync(__dirname + "/lines.js", "utf8");
const model = new Function(source + `
const tasks = [
  [1,"Общая",1,null,"2027-01-01","2027-05-07"],
  [2,"Размер А",1,null,"2027-01-10","2027-04-30"],
  [3,"Этап",1,2,"2027-02-01","2027-04-30"],
  [4,"Размер Б",1,null,"2027-01-11","2027-03-01"],
  [5,"Свободный",1,null,"2027-02-01","2027-02-28"]
];
const projectLines={1:1,2:1,4:1}, productLibrary=[[1,"Зима"],[2,"Лето"]];
const rowIds=tasks.map(t=>t[0]), selectedLine=0, closed=[];
const executionRecords={3:{finish:"2027-05-15"},1:{finish:"2027-05-20"}};
commonTasks.add(1);
return {lineTree,linePlan,closed,foldedLines,lineSettings,tasks};
`)();
const [line] = model.lineTree();
assert.equal(line.first, "2027-01-01");
assert.equal(line.last, "2027-04-30");
assert.equal(line.finish, "2027-05-15");
assert.equal(model.linePlan(2).last, undefined);
assert.equal(model.linePlan(1, model.tasks.slice(0,1)).last, "2027-05-07");
model.lineSettings[1] = [1,"2027-01-05"];
assert.equal(model.linePlan(1).first, "2027-01-05");
model.closed.push(1);
assert(!model.lineTree().some(r=>r.i===2));
model.foldedLines.add(1);
assert.deepEqual(model.lineTree().map(r=>r.key??"task"), [1,2,0,"task"]);
