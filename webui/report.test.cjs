const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const {jsPDF} = require('./vendor/jspdf.umd.min.js')
const ExcelJS = require('./vendor/exceljs.min.js')

async function main() {
  const script = fs.readFileSync(path.join(__dirname, 'report.js'), 'utf8')
  const create = new Function('names', 'day', 'dayHours', 'capacityFor', 'employees', 'tasks',
    'const plannedAssignments = task => [{employee: task[2], start: task[4], finish: task[5], hours: task[6]}];\n' + script + '\nreturn {reportData, makePDF, makeExcel, hoursText, percent}')
  const context = create(['Иванова'], 86400000, () => [6], () => 5, [[1,'Иванова',25]], [
    [1,'Проект',1,null,'2026-12-14','2026-12-18',0],
    [2,'Задача',1,1,'2026-12-14','2026-12-18',30],
  ])
  assert.equal(context.hoursText(388.79999999999984), '388,8 ч')
  assert.equal(context.hoursText(117.60000000000001), '117,6 ч')
  assert.equal(context.hoursText(528), '528 ч')
  assert.equal(context.percent(388.8/528), '73,6%')
  const report = context.reportData('2026-12-14', '2026-12-18', [0], 2, true)
  assert.deepEqual(Array.from(report.total), [30, 25, 1.2, 5, 0])
  const font = fs.readFileSync(path.join(__dirname, 'vendor', 'DejaVuSans.ttf')).toString('base64')
  const pdf = Buffer.from(await context.makePDF(report, jsPDF, font))
  assert.ok(pdf.toString('ascii', 0, 5) === '%PDF-')
  assert.ok(pdf.includes(Buffer.from('/FontFile2')))
  const workbook = new ExcelJS.Workbook()
  await workbook.xlsx.load(await context.makeExcel(report, ExcelJS))
  assert.deepEqual(workbook.worksheets.map(sheet => sheet.name), ['Сводка', 'Детализация', 'Проекты и задачи'])
  assert.equal(workbook.getWorksheet('Проекты и задачи').getCell('D6').value, report.total[0])
  assert.equal(workbook.getWorksheet('Сводка').getCell('A6').value, 'Иванова')
  assert.equal(workbook.getWorksheet('Сводка').getCell('B6').value, 30)
  const fractional = create(['Тест'],86400000,()=>[13.6],()=>8,[[1,'Тест',40]],[
    [1,'Анализ',1,null,'2026-09-01','2026-09-29',68],
  ]).reportData('2026-09-01','2026-09-29',[0],2)
  await workbook.xlsx.load(await context.makeExcel(fractional, ExcelJS))
  const [summary, detail, tasks] = workbook.worksheets
  assert.equal(summary.getCell('B6').value, fractional.total[0])
  assert.equal(summary.getCell('B6').numFmt, '#,##0.0')
  assert.equal(summary.getCell('D6').numFmt, '0.0%')
  assert.equal(detail.getCell('C6').numFmt, '#,##0.0')
  assert.equal(tasks.getCell('D6').numFmt, '#,##0.0')
  console.log('PDF and XLSX OK')
}

main().catch(error => {
  console.error(error)
  process.exitCode = 1
})
