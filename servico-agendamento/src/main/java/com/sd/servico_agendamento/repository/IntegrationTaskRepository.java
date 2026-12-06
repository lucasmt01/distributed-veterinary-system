package com.sd.servico_agendamento.repository;
import java.util.List;
import org.springframework.data.jpa.repository.JpaRepository;
import com.sd.servico_agendamento.model.IntegrationTask;
public interface IntegrationTaskRepository extends JpaRepository<IntegrationTask,Long> {
    List<IntegrationTask> findTop20ByProcessedFalseOrderByIdAsc();
}
