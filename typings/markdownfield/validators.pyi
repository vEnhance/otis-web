class Validator:
    allowed_tags: set[str]
    allowed_attrs: dict[str, set[str]]

VALIDATORS: dict[str, Validator]
VALIDATOR_STANDARD: Validator
VALIDATOR_CLASSY: Validator
VALIDATOR_NULL: Validator
