def get_bot_response(query: str) -> str:
    """A simple rule-based chatbot for app-specific queries."""
    query = query.lower().strip()

    if "attendance" in query and ("mark" in query or "log" in query):
        return "To log attendance, navigate to the 'Webcam Mode' page and use the mobile app to send a frame via the API."
    elif "risk" in query or "dropout" in query:
        return "The Dropout Risk Alert uses a predictive machine learning model to flag students at risk based on their attendance and other historical data."
    elif "camera" in query or "feed" in query:
        return "The camera feed uses a mobile IP Webcam app which POSTs data to the system's dedicated API endpoint for processing."
    elif "help" in query or "support" in query:
        return "I am the EduSense Assistant. I can help you with questions about dashboard features, API endpoints, and system operation."
    else:
        return "I'm sorry, I am a dedicated assistant for the EduSense app. I can only answer questions related to the system's features."