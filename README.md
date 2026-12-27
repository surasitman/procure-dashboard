# เร่งรัดการจัดซื้อจัดจ้าง ปีงบประมาณ 2570

Dashboard ติดตามการจัดซื้อจัดจ้างตั้งแต่ต้นน้ำถึงปลายน้ำ เชื่อมข้อมูลด้วยรหัสโครงการ (เช่น P2651994)

**เปิดดู:** https://surasitman.github.io/procure-dashboard/

| ขั้น | ที่มา |
|---|---|
| ต้นน้ำ: วางแผน | myProject (โฟลเดอร์ `Project`) |
| กลางน้ำ: ยื่นคำขอ | RPS Request (โฟลเดอร์ `RPS`) |
| ปลายน้ำ: จัดซื้อจัดจ้าง | PABI (โฟลเดอร์ `PR` และ `Procure`) |

## อัปเดตข้อมูล

ไฟล์ Excel ต้นฉบับไม่อยู่ใน repo นี้ ให้วาง repo เป็นโฟลเดอร์ `dashboard` ข้างโฟลเดอร์ข้อมูล:

```
Procure/
  Project/   Project.xlsx, ProjectExpensePlan.xlsx
  RPS/       2561.xls ... 2570.xls (แท็บวิเคราะห์ RPS ใช้ทุกปีที่มี)
  PR/        2569.xlsx, 2570.xlsx
  Procure/   procure.xlsx (PB2_purchase_tracking)
  dashboard/ (repo นี้)
```

แล้วรัน (ต้องมี Python พร้อม `pandas` และ `openpyxl`):

```
python dashboard/build_data.py
```

สคริปต์จะสร้าง `data/*.json` และหน้าเว็บ 2 ฉบับ คือ `docs/index.html` (ฉบับสาธารณะ ไม่มีชื่อผู้ดำเนินการในแท็บวิเคราะห์ RPS) และ `index.html` (ฉบับเต็ม ใช้ในเครื่อง ไม่อยู่ใน repo) นิยามและข้อจำกัดของตัวเลขอยู่ท้ายหน้า Dashboard
