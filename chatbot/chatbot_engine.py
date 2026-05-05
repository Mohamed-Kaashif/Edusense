from chatbot.rag_engine import generate_rag_response
import pandas as pd
import re

def get_bot_response(query: str, master_df: pd.DataFrame, daily_df: pd.DataFrame) -> str:
    query_lower = query.lower().strip()

    # ---------------------------
    # 🔥 PART 1: LIVE DATA LOGIC
    # ---------------------------

    if "total students" in query_lower:
        return f"Total students: {len(master_df) - 1}"

    if "present today" in query_lower:
        present = len(daily_df['student_id'].unique())
        return f"{present} students are present today."

    if "absent today" in query_lower:
        total = len(master_df) - 1
        present = len(daily_df['student_id'].unique())
        return f"{total - present} students are absent today."

    if "attendance above" in query_lower or "attendance below" in query_lower:
        match = re.search(r'(\d+)', query_lower)
        if not match:
            return "Please specify a percentage."

        threshold = int(match.group(1)) / 100

        master_df['attendance_rate'] = master_df['attendance_count'] / master_df['total_days']

        if "above" in query_lower:
            result = master_df[master_df['attendance_rate'] >= threshold]
        else:
            result = master_df[master_df['attendance_rate'] < threshold]

        return f"{len(result)} students match your condition."

    # ---------------------------
    # 🧠 PART 2: RAG (GEMINI)
    # ---------------------------

    try:
        return generate_rag_response(query)

    except Exception as e:
        return f"AI Error: {str(e)}"