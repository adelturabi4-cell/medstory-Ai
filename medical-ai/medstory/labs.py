"""Shared laboratory vocabulary for report parsing and offline statistical checks."""
from .conditions import observations

# Each entry names a source column and a literal report alias. Distinct assays stay separate.
LAB_FIELDS = {
    "BIOPRO_J": {"LBXSCR":("creatinine","Serum creatinine"), "LBXSGL":("glucose","Serum glucose"),
                 "LBXSAL":("albumin","Serum albumin"),"LBXSATSI":("alt","ALT"),
                 "LBXSASSI":("ast","AST"),"LBXSBU":("bun","BUN"),"LBXSKSI":("potassium","Potassium"),
                 "LBXSNASI":("sodium","Sodium"),"LBXSCA":("calcium","Calcium"),
                 "LBXSTB":("bilirubin","Total bilirubin")},
    "GHB_J":{"LBXGH":("hba1c","HbA1c")},
    "GLU_J":{"LBXGLU":("glucose","Fasting glucose")},
    "ALB_CR_J":{"URXUMA":("urine_albumin","Urine albumin"),"URXUCR":("urine_creatinine","Urine creatinine"),
                "URDACT":("urine_acr","Urine albumin creatinine ratio")},
    "CBC_J":{"LBXHGB":("hemoglobin","Hemoglobin"),"LBXHCT":("hematocrit","Hematocrit"),
             "LBXWBCSI":("wbc","WBC"),"LBXRBCSI":("rbc","RBC"),"LBXPLTSI":("platelets","Platelets")},
    "TCHOL_J":{"LBXTC":("total_cholesterol","Total cholesterol")},
    "HDL_J":{"LBDHDD":("hdl","HDL cholesterol")},
    "TRIGLY_J":{"LBXTR":("triglycerides","Triglycerides"),"LBDLDL":("ldl","LDL cholesterol")},
    "SSTROP_A":{"SSTNT":("troponin","hs-Troponin T (Roche)"),
                "SSTNIA":("troponin","hs-Troponin I (Abbott)"),
                "SSTNIS":("troponin","hs-Troponin I (Siemens)"),
                "SSTNIO":("troponin","hs-Troponin I (Ortho)")},
}


def analyze_report(text):
    return [item for item in observations(text) if item["kind"] not in ("brain_imaging","ecg")]
