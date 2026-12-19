"""Eligibility gate; actual training awaits observed data and a split specification."""
def train(dataset=None,manifest=None):
    if dataset is None or not manifest or manifest.get("label_origin")!="observed":
        raise ValueError("Observed wildfire labels and a leakage-safe split manifest are required; synthetic training is prohibited")
    raise NotImplementedError("Source-specific training requires audited real data and approved feature/target semantics")
if __name__=="__main__":
    try:train()
    except ValueError as exc:raise SystemExit(str(exc))
