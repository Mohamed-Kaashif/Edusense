import pandas as pd
import json

def inspect_csv(filepath):
    try:
        df = pd.read_csv(filepath)
        return {"columns": list(df.columns), "sample": df.head(2).to_dict(orient='records'), "count": len(df)}
    except Exception as e:
        return str(e)

def inspect_excel(filepath):
    try:
        xls = pd.ExcelFile(filepath)
        res = {}
        for sheet_name in xls.sheet_names:
            df = pd.read_excel(xls, sheet_name=sheet_name)
            res[sheet_name] = {"columns": list(df.columns), "sample": df.head(2).to_dict(orient='records'), "count": len(df)}
        return res
    except Exception as e:
        return str(e)

out = {
    "students_master.csv": inspect_csv("d:/Programming/EduSense/data/students_master.csv"),
    "attendance_2025-12-08.csv": inspect_csv("d:/Programming/EduSense/data/attendance_2025-12-08.csv"),
    "attendance_2025-12-09.csv": inspect_csv("d:/Programming/EduSense/data/attendance_2025-12-09.csv"),
    "master_student.xlsx": inspect_excel("d:/Programming/EduSense/master_student.xlsx")
}

print(json.dumps(out, indent=2))
