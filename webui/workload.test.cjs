const assert = require("node:assert/strict");
const fs = require("node:fs");
const read = file => fs.readFileSync(__dirname + "/" + file, "utf8");
const page = read("planner.html");
const model = new Function(`
  const day=86400000, names=["А","Б"], employees=[[1,"А",40],[2,"Б",20]];
  const annualFunds={2026:{routine:1},2027:{routine:1.6}};
  const monday=Date.UTC(2027,0,4), hoursByDay=new Map([[monday,[34,17]]]);
  ${read("workload.js")}
  ${page.slice(page.indexOf("let includeRoutine="),page.indexOf("let personIndex="))}
  return {monday,weeklyHours,dayHours,routinePeriod,loadPercent,enable(){includeRoutine=true}};
`)();
const {monday,weeklyHours,dayHours,routinePeriod,loadPercent} = model;
assert.equal(loadPercent(weeklyHours(new Date(monday))[0],0),85);
model.enable();
const hours = weeklyHours(new Date(monday));
assert.equal(loadPercent(hours[0],0),105);
assert.equal(loadPercent(hours[1],1),105);
assert.equal(routinePeriod(monday,2,false),12);
assert.deepEqual(dayHours(Date.UTC(2027,0,3)),[0,0]);
assert.equal(routinePeriod(Date.UTC(2027,0,1),0,false),5.6);
assert.deepEqual(dayHours(Date.UTC(2028,0,3)),[0,0]);
