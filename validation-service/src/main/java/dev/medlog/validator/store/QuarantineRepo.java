package dev.medlog.validator.store;

import org.springframework.data.mongodb.repository.MongoRepository;

import java.util.List;

public interface QuarantineRepo extends MongoRepository<QuarantinedRecord, String> {
    List<QuarantinedRecord> findByBatchId(String batchId);
}
