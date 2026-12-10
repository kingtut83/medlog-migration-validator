package dev.medlog.validator.store;

import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.mongodb.repository.MongoRepository;

import java.util.List;

public final class Repositories {
    private Repositories() {}

    public interface MigratedItemRepo extends JpaRepository<MigratedItem, String> {}

    public interface BatchRunRepo extends JpaRepository<BatchRun, String> {}

    public interface QuarantineRepo extends MongoRepository<QuarantinedRecord, String> {
        List<QuarantinedRecord> findByBatchId(String batchId);
    }
}
