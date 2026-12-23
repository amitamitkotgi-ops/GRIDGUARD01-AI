"""Re-fit a separate research model. Never write to the serving model path."""
import hashlib
import json
import sys

import numpy as np
import pandas as pd
import sklearn
from sklearn.metrics import confusion_matrix
from ai_models.anomaly_detection.model import build_model
from ai_models.common.feature_engineering import EXTENDED_FEATURE_COLUMNS as features, add_derived_features
from ai_models.common.preprocessing import fit_scaler
from ai_models.energy_forecasting.predict import forecast_energy


def synthetic():
    rng = np.random.default_rng(42)
    n = 7200
    fault = (np.arange(n) >= 3600) & (np.arange(n) % 600 < 60)
    voltage = rng.normal(12, .1, n)
    current = rng.normal(1.5, .12, n) + fault*2
    power = voltage*current
    return pd.DataFrame(dict(timestamp=pd.date_range("2025-01-01", periods=n, freq="5s", tz="UTC"),
        source="simulator", equipment_id="experiment",device_id="synthetic",label=fault.astype(int),
        voltage_v=voltage,current_a=current,power_w=power,temperature_c=rng.normal(35,2,n)+fault*30,
        energy_wh=power/720))


def ratio(num, den):
    return float(num/den) if den else None


def evaluate(df):
    df = df.copy()
    df["timestamp"] = pd.to_datetime(df.timestamp,utc=True,errors="raise")
    df = df.sort_values("timestamp").reset_index(drop=True)
    for col in ("source","device_id","equipment_id"):
        if df[col].isna().any() or df[col].nunique()!=1:
            raise ValueError("Supply one source, device and equipment")
    if (df.source.iloc[0] not in ("hardware","simulator") or df.timestamp.isna().any()
            or df.timestamp.duplicated().any() or not df.label.isin([0,1]).all()):
        raise ValueError("Invalid provenance, time or label")
    split = len(df)//2
    report = dict(version="if-ewma-1", sklearn=sklearn.__version__, source=df.source.iloc[0],
                  sha256=hashlib.sha256(df.to_csv(index=False).encode()).hexdigest(),
                  rows=len(df), split=split, features=features)
    x = add_derived_features(df)[features].to_numpy(dtype=float)
    valid = np.isfinite(x).all(axis=1)
    train = x[:split][valid[:split] & (df.label.values[:split]==0)]
    test = x[split:][valid[split:]]
    if len(train)<20 or not len(test):
        raise ValueError("Insufficient eligible rows")
    scaler = fit_scaler(train)
    model = build_model().fit(scaler.transform(train))
    predicted = model.score_samples(scaler.transform(test)) <= -.63
    actual = df.label.values[split:][valid[split:]]
    tn,fp,fn,tp = map(int,confusion_matrix(actual,predicted,labels=[0,1]).ravel())
    report.update(train_normal=len(train),excluded=int((~valid).sum()),matrix=[[tn,fp],[fn,tp]],
                  precision=ratio(tp,tp+fp),recall=ratio(tp,tp+fn),f1=ratio(2*tp,2*tp+fp+fn),
                  fpr=ratio(fp,tn+fp),fnr=ratio(fn,tp+fn))
    errors = []
    for i in range(max(24,split),len(df)-719,720):
        window = df.iloc[i-24:i+720]
        if not (window.timestamp.diff().iloc[1:]==pd.Timedelta(seconds=5)).all() or not np.isfinite(window.power_w).all():
            continue
        past = window.iloc[:24]
        target = window.power_w.iloc[24:].mean()
        errors.append([target,forecast_energy(past.to_dict("records"))["predicted_energy_wh"],
                       past.power_w.mean(),past.power_w.iloc[-1]])
    report["hours"] = len(errors)
    if errors:
        target,*forecasts = np.array(errors).T
        for name,pred in zip(("ewma","mean","last"),forecasts):
            diff = pred-target
            mask = target!=0
            report[name] = dict(mae=np.abs(diff).mean(),rmse=np.sqrt((diff**2).mean()),
                mape=100*np.abs(diff[mask]/target[mask]).mean() if mask.any() else None)
    return report


if __name__=="__main__":
    print(json.dumps(evaluate(pd.read_csv(sys.argv[1]) if len(sys.argv)>1 else synthetic()),
                     indent=2, allow_nan=False))
