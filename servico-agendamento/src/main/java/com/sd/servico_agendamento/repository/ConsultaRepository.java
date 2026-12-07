package com.sd.servico_agendamento.repository;

import com.sd.servico_agendamento.model.Consulta;
import com.sd.servico_agendamento.model.StatusConsulta;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.stereotype.Repository;

import java.util.List;

@Repository
public interface ConsultaRepository extends JpaRepository<Consulta, Long> {
    @org.springframework.data.jpa.repository.Lock(jakarta.persistence.LockModeType.PESSIMISTIC_WRITE)
    @org.springframework.data.jpa.repository.Query("select c from Consulta c where c.id = :id")
    java.util.Optional<Consulta> lockById(@org.springframework.data.repository.query.Param("id") Long id);
    List<Consulta> findByTutorId(Long tutorId);
    List<Consulta> findByVeterinarioId(Long veterinarioId);
    List<Consulta> findByStatus(StatusConsulta status);

    @org.springframework.data.jpa.repository.Query("SELECT COUNT(c) > 0 FROM Consulta c JOIN c.horario h " +
           "WHERE c.veterinarioId = :veterinarioId " +
           "AND c.status <> 'CANCELADA' " +
           "AND h.dataHora > :start " +
           "AND h.dataHora < :end")
    boolean existsOverlapping(@org.springframework.data.repository.query.Param("veterinarioId") Long veterinarioId,
                             @org.springframework.data.repository.query.Param("start") java.time.LocalDateTime start, 
                             @org.springframework.data.repository.query.Param("end") java.time.LocalDateTime end);
}
