package dev.medlog.validator.store;

import dev.medlog.validator.model.LegacyItemRecord;
import dev.medlog.validator.rules.RuleResult;
import org.springframework.data.annotation.Id;
import org.springframework.data.mongodb.core.mapping.Document;

import java.time.Instant;
import java.util.List;

/**
 * Rejected records go to MongoDB: the raw legacy row plus every rule it broke,
 * kept as a flexible document so analysts can triage and re-submit.
 */
@Document(collection = "quarantine")
public record QuarantinedRecord(
        @Id String id,
        String batchId,
        Instant quarantinedAt,
        LegacyItemRecord raw,
        List<RuleResult> findings
) {}
