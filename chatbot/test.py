from chatbot.chatbot_engine import get_bot_response
import pandas as pd

# --- Dummy data (for testing) ---
master_data = {
    "student_id": ["S1", "S2"],
    "name": ["Kaashif", "Aman"],
    "attendance_count": [4, 40],
    "total_days": [50, 50]
}


daily_data = {
    "student_id": ["S2"]
}

master_df = pd.DataFrame(master_data)
daily_df = pd.DataFrame(daily_data)



print("\n🤖 EduSense Chatbot Test (type 'exit' to stop)\n")

while True:
    query = input("You: ")

    if query.lower() == "exit":
        break

    response = get_bot_response(query, master_df, daily_df)

    print("Bot:", response)