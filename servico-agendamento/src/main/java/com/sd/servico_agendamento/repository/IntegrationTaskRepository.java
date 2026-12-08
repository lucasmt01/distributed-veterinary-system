package com.sd.servico_agendamento.repository;

import com.sd.servico_agendamento.model.IntegrationTask;
import org.springframework.data.jpa.repository.JpaRepository;

public interface IntegrationTaskRepository extends JpaRepository<IntegrationTask, Long> {
}
