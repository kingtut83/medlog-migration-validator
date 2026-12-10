package dev.medlog.validator.model;

/**
 * One row from the legacy medical logistics inventory extract.
 * Fields arrive as strings on purpose: legacy extracts are untyped, and
 * type/format checking is part of what the rules validate.
 */
public record LegacyItemRecord(
        String recordId,
        String nsn,              // National Stock Number, format 1234-56-789-0123
        String itemDescription,
        String unitOfIssue,      // EA, BX, PG, CS, BT, KT
        String quantityOnHand,
        String unitPrice,
        String lotNumber,
        String expirationDate,   // ISO yyyy-MM-dd
        String siteDodaac,       // 6-character activity address code
        String lastTransactionDate
) {}
