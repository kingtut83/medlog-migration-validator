package dev.medlog.validator.rules;

import dev.medlog.validator.model.LegacyItemRecord;
import org.springframework.stereotype.Service;

import java.util.HashSet;
import java.util.List;
import java.util.Set;

@Service
public class ValidationEngine {

    private final RuleCatalog catalog;

    public ValidationEngine(RuleCatalog catalog) {
        this.catalog = catalog;
    }

    public record RecordOutcome(LegacyItemRecord record, List<RuleResult> findings) {
        public boolean rejected() {
            return findings.stream().anyMatch(f -> f.severity() == RuleResult.Severity.ERROR);
        }
    }

    /** Validates a batch, including the cross-record duplicate check (DUP-001). */
    public List<RecordOutcome> validate(List<LegacyItemRecord> batch) {
        Set<String> seen = new HashSet<>();
        return batch.stream().map(rec -> {
            var findings = new java.util.ArrayList<RuleResult>();
            catalog.all().forEach(rule -> rule.evaluate(rec).ifPresent(findings::add));
            if (rec.recordId() != null && !seen.add(rec.recordId())) {
                findings.add(new RuleResult("DUP-001", RuleResult.Severity.ERROR, "recordId",
                        "duplicate recordId '" + rec.recordId() + "' in batch"));
            }
            return new RecordOutcome(rec, List.copyOf(findings));
        }).toList();
    }
}
