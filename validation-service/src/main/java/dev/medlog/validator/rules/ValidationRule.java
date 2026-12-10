package dev.medlog.validator.rules;

import dev.medlog.validator.model.LegacyItemRecord;

import java.util.Optional;

/**
 * A single data-quality rule. Each rule carries its own metadata
 * (id, field, description) so the rule catalog doubles as a data dictionary.
 */
public interface ValidationRule {
    String id();
    String field();
    String description();
    RuleResult.Severity severity();

    /** Returns a failure message if the record breaks the rule, empty if it passes. */
    Optional<String> check(LegacyItemRecord record);

    default Optional<RuleResult> evaluate(LegacyItemRecord record) {
        return check(record).map(msg -> new RuleResult(id(), severity(), field(), msg));
    }
}
