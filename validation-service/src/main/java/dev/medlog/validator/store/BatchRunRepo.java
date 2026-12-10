package dev.medlog.validator.store;

import org.springframework.data.jpa.repository.JpaRepository;

public interface BatchRunRepo extends JpaRepository<BatchRun, String> {}
