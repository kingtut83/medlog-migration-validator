package dev.medlog.validator.store;

import jakarta.persistence.*;

import java.time.Instant;

/** Audit row for each batch that passes through validation. */
@Entity
@Table(name = "batch_run")
public class BatchRun {
    @Id
    private String batchId;
    private Instant receivedAt;
    private int totalRecords;
    private int acceptedRecords;
    private int rejectedRecords;
    private int warningCount;

    protected BatchRun() {}

    public BatchRun(String batchId, Instant receivedAt, int total, int accepted, int rejected, int warnings) {
        this.batchId = batchId;
        this.receivedAt = receivedAt;
        this.totalRecords = total;
        this.acceptedRecords = accepted;
        this.rejectedRecords = rejected;
        this.warningCount = warnings;
    }

    public String getBatchId() { return batchId; }
    public Instant getReceivedAt() { return receivedAt; }
    public int getTotalRecords() { return totalRecords; }
    public int getAcceptedRecords() { return acceptedRecords; }
    public int getRejectedRecords() { return rejectedRecords; }
    public int getWarningCount() { return warningCount; }
}
