const amqp = require('amqplib');
const config = require('./config');
const emailService = require('./emailService');
const QUEUE = 'notificacoes.veterinaria';

class RabbitMQService {
  constructor() { this.isConnected = false; this.stopping = false; this.timer = null; }
  async connect() {
    if (this.stopping) return;
    try {
      this.connection = await amqp.connect(config.rabbitmq.url + '?heartbeat=10');
      this.connection.on('error', error => console.error('Erro AMQP:', error.message));
      this.connection.on('close', () => { this.isConnected = false; this.reconnect(); });
      const channel = await this.connection.createConfirmChannel();
      this.channel = channel;
      channel.on('error', error => console.error('Erro de canal:', error.message));
      await channel.assertExchange(config.rabbitmq.exchange, 'topic', { durable: true });
      await channel.assertExchange('notificacoes.dead', 'fanout', { durable: true });
      await channel.assertQueue(QUEUE + '.dead', { durable: true });
      await channel.bindQueue(QUEUE + '.dead', 'notificacoes.dead', '');
      await channel.assertQueue(QUEUE, { durable: true, arguments: { 'x-dead-letter-exchange': 'notificacoes.dead' } });
      await channel.bindQueue(QUEUE, config.rabbitmq.exchange, config.rabbitmq.topic);
      await channel.assertQueue(QUEUE + '.retry', { durable: true, arguments: {
        'x-message-ttl': 5000, 'x-dead-letter-exchange': config.rabbitmq.exchange,
        'x-dead-letter-routing-key': config.rabbitmq.topic
      } });
      await channel.prefetch(1);
      await channel.consume(QUEUE, async msg => {
        if (!msg) return;
        // Correlation-id vindo do serviço que publicou (header AMQP ou correlationId)
        const rid = msg.properties.headers?.['x-request-id'] || msg.properties.correlationId || '-';
        try {
          let data;
          try { data = JSON.parse(msg.content.toString()); } catch { throw new TypeError('JSON inválido'); }
          if (!data || typeof data.email !== 'string' || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(data.email) ||
              typeof data.assunto !== 'string' || typeof data.mensagem !== 'string') throw new TypeError('Contrato inválido');
          const result = await emailService.sendEmail(data.email, data.assunto, data.mensagem, rid);
          if (!result.success) throw new Error(result.error);
          channel.ack(msg);
          console.log(`[rid=${rid}] Notificação entregue:`, data.assunto);
        } catch (error) {
          const retries = Number(msg.properties.headers?.retries || 0);
          console.error(`[rid=${rid}] Falha de notificação:`, error.message, 'tentativas:', retries);
          if (error instanceof TypeError || retries >= 5) channel.nack(msg, false, false);
          else {
            try {
              channel.sendToQueue(QUEUE + '.retry', msg.content, { persistent: true, contentType: 'application/json',
                correlationId: rid, headers: { retries: retries + 1, 'x-request-id': rid } });
              await channel.waitForConfirms();
              channel.ack(msg);
            } catch { try { await this.connection.close(); } catch {} }
          }
        }
      });
      this.isConnected = true;
      console.log('Consumidor AMQP pronto:', QUEUE);
    } catch (error) { console.error('AMQP indisponível:', error.message); this.reconnect(); }
  }
  reconnect() {
    if (this.stopping || this.timer) return;
    this.timer = setTimeout(() => { this.timer = null; this.connect(); }, 5000);
  }
  async close() {
    this.stopping = true; clearTimeout(this.timer);
    try { await this.channel?.close(); await this.connection?.close(); } catch {}
  }
}
module.exports = new RabbitMQService();
