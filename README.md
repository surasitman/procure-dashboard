# เร่งรัดการจัดซื้อจัดจ้าง ปีงบประมาณ 2570

Dashboard ติดตามการจัดซื้อจัดจ้างตั้งแต่ต้นน้ำถึงปลายน้ำ เชื่อมข้อมูลด้วยรหัสโครงการ (เช่น P2651994)

**เปิดดู:** https://surasitman.github.io/procure-dashboard/

| ขั้น | ที่มา |
|---|---|
| ต้นน้ำ: วางแผน | myProject (โฟลเดอร์ `Project`) |
| กลางน้ำ: ยื่นคำขอ | RPS Request (โฟลเดอร์ `RPS`) |
| ปลายน้ำ: จัดซื้อจัดจ้าง | PABI (โฟลเดอร์ `PR`) |

## อัปเดตข้อมูล

ไฟล์ Excel ต้นฉบับไม่อยู่ใน repo นี้ ให้วาง repo เป็นโฟลเดอร์ `dashboard` ข้างโฟลเดอร์ข้อมูล:

```
Procure/
  Project/   Project.xlsx, ProjectExpensePlan.xlsx
  RPS/       2568.xls, 2569.xls, 2570.xls
  PR/        2569.xlsx, 2570.xlsx
  dashboard/ (repo นี้)
```

แล้วรัน (ต้องมี Python พร้อม `pandas` และ `openpyxl`):

```
python dashboard/build_data.py
```

สคริปต์จะสร้าง `data/*.json` และ `index.html` ใหม่ นิยามและข้อจำกัดของตัวเลขอยู่ท้ายหน้า Dashboard
