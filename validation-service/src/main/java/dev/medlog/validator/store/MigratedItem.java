package dev.medlog.validator.store;

import jakarta.persistence.*;

import java.math.BigDecimal;
import java.time.LocalDate;

/** Clean, typed record written to the PostgreSQL target schema. */
@Entity
@Table(name = "migrated_item")
public class MigratedItem {
    @Id
    private String recordId;
    private String batchId;
    private String nsn;
    private String itemDescription;
    private String unitOfIssue;
    private long quantityOnHand;
    private BigDecimal unitPrice;
    private String lotNumber;
    private LocalDate expirationDate;
    private String siteDodaac;
    private LocalDate lastTransactionDate;

    protected MigratedItem() {}

    public MigratedItem(String recordId, String batchId, String nsn, String itemDescription,
                        String unitOfIssue, long quantityOnHand, BigDecimal unitPrice,
                        String lotNumber, LocalDate expirationDate, String siteDodaac,
                        LocalDate lastTransactionDate) {
        this.recordId = recordId;
        this.batchId = batchId;
        this.nsn = nsn;
        this.itemDescription = itemDescription;
        this.unitOfIssue = unitOfIssue;
        this.quantityOnHand = quantityOnHand;
        this.unitPrice = unitPrice;
        this.lotNumber = lotNumber;
        this.expirationDate = expirationDate;
        this.siteDodaac = siteDodaac;
        this.lastTransactionDate = lastTransactionDate;
    }

    public String getRecordId() { return recordId; }
}
