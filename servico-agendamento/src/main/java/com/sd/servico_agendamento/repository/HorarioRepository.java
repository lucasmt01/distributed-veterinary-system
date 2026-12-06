package com.sd.servico_agendamento.repository;

import com.sd.servico_agendamento.model.Horario;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.stereotype.Repository;

import java.time.LocalDateTime;
import java.util.List;
import java.util.Optional;

@Repository
public interface HorarioRepository extends JpaRepository<Horario, Long> {
    List<Horario> findByVeterinarioIdAndServicoAndDisponivelTrue(Long veterinarioId, String servico);
    List<Horario> findByVeterinarioIdAndDataHoraBetweenAndDisponivelTrue(Long veterinarioId, LocalDateTime start, LocalDateTime end);
    @org.springframework.data.jpa.repository.Lock(jakarta.persistence.LockModeType.PESSIMISTIC_WRITE)
    Optional<Horario> findByVeterinarioIdAndDataHora(Long veterinarioId, LocalDateTime dataHora);
}
