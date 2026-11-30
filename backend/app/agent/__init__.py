"""Lớp Agent — khác biệt cốt lõi so với pipeline.

Pipeline (nhánh master): thứ tự các bước do code quy định cứng.
Agent (nhánh này): LLM nhìn yêu cầu -> TỰ CHỌN công cụ nào, thứ tự nào, lặp cho tới khi
đủ thông tin để trả lời. Công cụ tái dùng chính các năng lực đã có của pipeline.
"""
