package dev.medlog.validator.rules;

import dev.medlog.validator.model.LegacyItemRecord;
import org.junit.jupiter.api.Test;

import java.util.List;

import static org.junit.jupiter.api.Assertions.*;

class ValidationEngineTest {

    private final ValidationEngine engine = new ValidationEngine(new RuleCatalog());

    private static LegacyItemRecord good(String id) {
        return new LegacyItemRecord(id, "6505-01-234-5678", "Gauze pad sterile 4x4", "BX",
                "120", "14.25", "LOT-88121", "2099-06-30", "W81XYZ", "2026-10-01");
    }

    @Test
    void cleanRecordPasses() {
        var out = engine.validate(List.of(good("R1"))).get(0);
        assertFalse(out.rejected());
        assertTrue(out.findings().isEmpty());
    }

    @Test
    void badNsnAndNegativeQuantityAreRejected() {
        var r = new LegacyItemRecord("R2", "6505-1-234-5678", "Syringe 10ml", "EA",
                "-5", "0.40", "LOT-1", "2099-01-01", "W81XYZ", "2026-10-01");
        var out = engine.validate(List.of(r)).get(0);
        assertTrue(out.rejected());
        var ids = out.findings().stream().map(RuleResult::ruleId).toList();
        assertTrue(ids.containsAll(List.of("FMT-001", "NUM-001")));
    }

    @Test
    void expiredItemIsWarningNotRejection() {
        var r = new LegacyItemRecord("R3", "6505-01-234-5678", "Saline 1L", "BT",
                "10", "3.10", "LOT-2", "2020-01-01", "W81XYZ", "2026-10-01");
        var out = engine.validate(List.of(r)).get(0);
        assertFalse(out.rejected());
        assertEquals("BUS-001", out.findings().get(0).ruleId());
    }

    @Test
    void duplicateIdsInBatchAreFlagged() {
        var outs = engine.validate(List.of(good("R9"), good("R9")));
        assertFalse(outs.get(0).rejected());
        assertTrue(outs.get(1).rejected());
        assertEquals("DUP-001", outs.get(1).findings().get(0).ruleId());
    }
}
