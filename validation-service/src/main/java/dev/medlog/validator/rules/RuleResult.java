package dev.medlog.validator.rules;

public record RuleResult(String ruleId, Severity severity, String field, String message) {
    public enum Severity { ERROR, WARNING }
}
