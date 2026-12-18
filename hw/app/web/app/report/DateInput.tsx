'use client';

/** ช่องเลือกวันของรายงาน: เปลี่ยนวันแล้วโหลดรายงานของวันนั้นทันที (ไม่ต้องกด Enter หรือปุ่ม) */
export default function DateInput({ date }: { date: string }) {
  return (
    <input
      data-testid="report-date"
      type="date"
      name="date"
      defaultValue={date}
      onChange={(e) => {
        const v = e.currentTarget.value;
        if (/^\d{4}-\d{2}-\d{2}$/.test(v) && v !== date) e.currentTarget.form?.requestSubmit();
      }}
    />
  );
}
