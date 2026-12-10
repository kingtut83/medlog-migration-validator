package dev.medlog.validator.rules;

import dev.medlog.validator.model.LegacyItemRecord;
import org.springframework.stereotype.Component;

import java.math.BigDecimal;
import java.time.LocalDate;
import java.time.format.DateTimeParseException;
import java.util.List;
import java.util.Optional;
import java.util.Set;
import java.util.function.Function;
import java.util.regex.Pattern;

import static dev.medlog.validator.rules.RuleResult.Severity.ERROR;
import static dev.medlog.validator.rules.RuleResult.Severity.WARNING;

/**
 * The full set of migration validation rules. Add a rule here and it is
 * automatically applied by the engine and published at GET /api/metadata/rules.
 */
@Component
public class RuleCatalog {

    private static final Pattern NSN = Pattern.compile("^\\d{4}-\\d{2}-\\d{3}-\\d{4}$");
    private static final Pattern DODAAC = Pattern.compile("^[A-Z0-9]{6}$");
    private static final Set<String> UNITS_OF_ISSUE = Set.of("EA", "BX", "PG", "CS", "BT", "KT");

    private final List<ValidationRule> rules = List.of(
            simple("REQ-001", "recordId", "Record ID is required", ERROR,
                    r -> blank(r.recordId()) ? "recordId is missing" : null),
            simple("FMT-001", "nsn", "NSN must match ####-##-###-####", ERROR,
                    r -> blank(r.nsn()) || !NSN.matcher(r.nsn()).matches()
                            ? "invalid NSN '" + r.nsn() + "'" : null),
            simple("REQ-002", "itemDescription", "Item description is required", ERROR,
                    r -> blank(r.itemDescription()) ? "itemDescription is missing" : null),
            simple("DOM-001", "unitOfIssue", "Unit of issue must be in the approved code list", ERROR,
                    r -> !UNITS_OF_ISSUE.contains(nz(r.unitOfIssue()).toUpperCase())
                            ? "unknown unit of issue '" + r.unitOfIssue() + "'" : null),
            simple("NUM-001", "quantityOnHand", "Quantity on hand must be a whole number >= 0", ERROR,
                    r -> {
                        try {
                            return Long.parseLong(nz(r.quantityOnHand()).trim()) < 0
                                    ? "negative quantity " + r.quantityOnHand() : null;
                        } catch (NumberFormatException e) {
                            return "non-numeric quantity '" + r.quantityOnHand() + "'";
                        }
                    }),
            simple("NUM-002", "unitPrice", "Unit price must be a positive decimal", ERROR,
                    r -> {
                        try {
                            return new BigDecimal(nz(r.unitPrice()).trim()).signum() <= 0
                                    ? "non-positive price " + r.unitPrice() : null;
                        } catch (NumberFormatException e) {
                            return "non-numeric price '" + r.unitPrice() + "'";
                        }
                    }),
            simple("FMT-002", "siteDodaac", "DODAAC must be 6 uppercase alphanumeric characters", ERROR,
                    r -> blank(r.siteDodaac()) || !DODAAC.matcher(r.siteDodaac()).matches()
                            ? "invalid DODAAC '" + r.siteDodaac() + "'" : null),
            simple("DTE-001", "expirationDate", "Expiration date must be a valid ISO date when present", ERROR,
                    r -> blank(r.expirationDate()) || parseDate(r.expirationDate()) != null
                            ? null : "unparseable expirationDate '" + r.expirationDate() + "'"),
            simple("BUS-001", "expirationDate", "Item is past its expiration date (flag for disposal review)", WARNING,
                    r -> {
                        LocalDate d = parseDate(r.expirationDate());
                        return d != null && d.isBefore(LocalDate.now()) ? "expired on " + d : null;
                    }),
            simple("BUS-002", "lotNumber", "Lot number expected for items with an expiration date", WARNING,
                    r -> !blank(r.expirationDate()) && blank(r.lotNumber())
                            ? "dated item has no lot number" : null)
    );

    public List<ValidationRule> all() {
        return rules;
    }

    // ---- helpers ---------------------------------------------------------

    private static ValidationRule simple(String id, String field, String description,
                                         RuleResult.Severity severity,
                                         Function<LegacyItemRecord, String> logic) {
        return new ValidationRule() {
            public String id() { return id; }
            public String field() { return field; }
            public String description() { return description; }
            public RuleResult.Severity severity() { return severity; }
            public Optional<String> check(LegacyItemRecord r) { return Optional.ofNullable(logic.apply(r)); }
        };
    }

    private static boolean blank(String s) { return s == null || s.isBlank(); }
    private static String nz(String s) { return s == null ? "" : s; }

    private static LocalDate parseDate(String s) {
        if (blank(s)) return null;
        try {
            return LocalDate.parse(s.trim());
        } catch (DateTimeParseException e) {
            return null;
        }
    }
}
