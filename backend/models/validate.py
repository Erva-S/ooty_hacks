"""Validation entry point intentionally refuses missing real observations."""
def validate(model=None,observations=None,split_manifest=None):
    if model is None or observations is None or split_manifest is None:
        raise ValueError("A trained model, untouched observed validation data and split manifest are required")
    raise NotImplementedError("Real-data validation must be implemented against the audited label schema")
