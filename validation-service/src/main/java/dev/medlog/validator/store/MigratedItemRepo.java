package dev.medlog.validator.store;

import org.springframework.data.jpa.repository.JpaRepository;

public interface MigratedItemRepo extends JpaRepository<MigratedItem, String> {}
