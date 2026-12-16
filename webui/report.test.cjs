const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const {jsPDF} = require('./vendor/jspdf.umd.min.js')
const ExcelJS = require('./vendor/exceljs.min.js')

async function main() {
  const script = fs.readFileSync(path.join(__dirname, 'report.js'), 'utf8')
  const create = new Function('names', 'day', 'dayHours', 'capacityFor', 'employees', 'tasks',
    script + '\nreturn {reportData, makePDF, makeExcel}')
  const context = create(['Иванова'], 86400000, () => [6], () => 5, [[1,'Иванова',25]], [
    [1,'Проект',1,null,'2026-12-14','2026-12-18',0],
    [2,'Задача',1,1,'2026-12-14','2026-12-18',30],
  ])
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
  console.log('PDF and XLSX OK')
}

main().catch(error => {
  console.error(error)
  process.exitCode = 1
})
