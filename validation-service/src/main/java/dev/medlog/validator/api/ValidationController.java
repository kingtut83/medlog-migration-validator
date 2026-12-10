package dev.medlog.validator.api;

import dev.medlog.validator.model.LegacyItemRecord;
import dev.medlog.validator.rules.RuleCatalog;
import dev.medlog.validator.rules.RuleResult;
import dev.medlog.validator.rules.ValidationEngine;
import dev.medlog.validator.store.*;
import dev.medlog.validator.store.Repositories.*;
import org.springframework.http.ResponseEntity;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.bind.annotation.*;

import java.math.BigDecimal;
import java.time.Instant;
import java.time.LocalDate;
import java.util.*;

@RestController
@RequestMapping("/api")
public class ValidationController {

    private final ValidationEngine engine;
    private final RuleCatalog catalog;
    private final MigratedItemRepo items;
    private final BatchRunRepo batches;
    private final QuarantineRepo quarantine;

    public ValidationController(ValidationEngine engine, RuleCatalog catalog, MigratedItemRepo items,
                                BatchRunRepo batches, QuarantineRepo quarantine) {
        this.engine = engine;
        this.catalog = catalog;
        this.items = items;
        this.batches = batches;
        this.quarantine = quarantine;
    }

    public record BatchSummary(String batchId, int total, int accepted, int rejected, int warnings,
                               Map<String, Long> failuresByRule) {}

    /**
     * Validate a batch of legacy rows. Clean rows land in PostgreSQL, rejected
     * rows land in the MongoDB quarantine collection. NiFi calls this endpoint.
     */
    @PostMapping("/validate/batch")
    @Transactional
    public BatchSummary validateBatch(@RequestBody List<LegacyItemRecord> batch,
                                      @RequestHeader(value = "X-Batch-Id", required = false) String batchIdHeader) {
        String batchId = Optional.ofNullable(batchIdHeader).orElse(UUID.randomUUID().toString());
        Instant now = Instant.now();
        var outcomes = engine.validate(batch);

        int accepted = 0, rejected = 0, warnings = 0;
        Map<String, Long> byRule = new TreeMap<>();
        List<MigratedItem> clean = new ArrayList<>();
        List<QuarantinedRecord> bad = new ArrayList<>();

        for (var o : outcomes) {
            for (RuleResult f : o.findings()) {
                byRule.merge(f.ruleId(), 1L, Long::sum);
                if (f.severity() == RuleResult.Severity.WARNING) warnings++;
            }
            if (o.rejected()) {
                rejected++;
                bad.add(new QuarantinedRecord(null, batchId, now, o.record(), o.findings()));
            } else {
                accepted++;
                clean.add(toEntity(o.record(), batchId));
            }
        }

        items.saveAll(clean);
        quarantine.saveAll(bad);
        batches.save(new BatchRun(batchId, now, batch.size(), accepted, rejected, warnings));
        return new BatchSummary(batchId, batch.size(), accepted, rejected, warnings, byRule);
    }

    @GetMapping("/batches")
    public List<BatchRun> listBatches() {
        return batches.findAll();
    }

    @GetMapping("/batches/{batchId}/quarantine")
    public List<QuarantinedRecord> quarantined(@PathVariable String batchId) {
        return quarantine.findByBatchId(batchId);
    }

    /** Rule catalog published as metadata (a lightweight data dictionary). */
    @GetMapping("/metadata/rules")
    public List<Map<String, String>> rules() {
        var list = new ArrayList<Map<String, String>>();
        catalog.all().forEach(r -> list.add(Map.of(
                "id", r.id(), "field", r.field(), "severity", r.severity().name(),
                "description", r.description())));
        list.add(Map.of("id", "DUP-001", "field", "recordId", "severity", "ERROR",
                "description", "Record ID must be unique within a batch"));
        return list;
    }

    @ExceptionHandler(IllegalArgumentException.class)
    public ResponseEntity<String> badRequest(IllegalArgumentException e) {
        return ResponseEntity.badRequest().body(e.getMessage());
    }

    private static MigratedItem toEntity(LegacyItemRecord r, String batchId) {
        return new MigratedItem(r.recordId(), batchId, r.nsn(), r.itemDescription().trim(),
                r.unitOfIssue().toUpperCase(), Long.parseLong(r.quantityOnHand().trim()),
                new BigDecimal(r.unitPrice().trim()), blankToNull(r.lotNumber()),
                date(r.expirationDate()), r.siteDodaac(), date(r.lastTransactionDate()));
    }

    private static String blankToNull(String s) { return s == null || s.isBlank() ? null : s.trim(); }

    private static LocalDate date(String s) {
        try {
            return s == null || s.isBlank() ? null : LocalDate.parse(s.trim());
        } catch (Exception e) {
            return null;
        }
    }
}
