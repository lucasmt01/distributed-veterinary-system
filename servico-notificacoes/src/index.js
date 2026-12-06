const rabbitmqService = require('./rabbitmq');
const emailService = require('./emailService');
const config = require('./config');

/**
 * Função assíncrona que coordena a inicialização de todos os componentes do serviço.
 */
async function startService() {
    console.log('🚀 Inicializando o Serviço de Notificações...\n');

    // Lista os parâmetros carregados para conferência visual no console
    console.log('📋 Parâmetros de Configuração:');
    console.log('   - Protocolo: AMQP/RabbitMQ');
    console.log(`   - Tópico: ${config.rabbitmq.topic}`);
    console.log(`   - Exchange: ${config.rabbitmq.exchange}`);
    console.log(`   - Host SMTP: ${config.email.host}`);
    console.log(`   - Ambiente: ${config.service.env}\n`);

    try {
        // Passo 1: Verificar conectividade SMTP
        console.log('📧 Verificando conectividade com o servidor de e-mail...');
        const emailConnected = await emailService.verifyConnection();

        if (!emailConnected) {
            console.warn('⚠️  Aviso: Não foi possível estabelecer conexão com o servidor SMTP.');
            console.warn('   O serviço permanecerá ativo, contudo, o envio de e-mails poderá falhar.\n');
        }

        // Passo 2: Conectar ao RabbitMQ
        await rabbitmqService.connect();

        console.log('\n✅ Serviço de Notificações inicializado com sucesso.');
        console.log('👂 Monitorando fila de mensagens...\n');

    } catch (error) {
        // Qualquer erro crítico durante a subida do serviço forçará o encerramento da aplicação
        console.error('❌ Erro crítico na inicialização do serviço:', error.message);
        process.exit(1); // Encerra o processo com código de erro 1
    }
}

/**
 * Tratamento do sinal SIGINT (geralmente gerado por Ctrl+C no terminal).
 */
process.on('SIGINT', async () => {
    console.log('\n\n⚠️  Sinal de interrupção recebido (SIGINT).');
    console.log('🛑 Finalizando processos e encerrando o serviço...');

    await rabbitmqService.close();
    process.exit(0);
});

/**
 * Tratamento do sinal SIGTERM (enviado por sistemas de orquestração como Docker ou Kubernetes).
 */
process.on('SIGTERM', async () => {
    console.log('\n\n⚠️  Sinal de término recebido (SIGTERM).');
    console.log('🛑 Encerrando o serviço de forma controlada...');

    await rabbitmqService.close();
    process.exit(0);
});

/**
 * Captura erros globais que não foram devidamente tratados com try/catch (Exceções Síncronas).
 */
process.on('uncaughtException', (error) => {
    console.error('❌ Erro não capturado:', error);
    process.exit(1);
});

/**
 * Captura rejeições de Promises que não possuem um catch associado (Exceções Assíncronas).
 */
process.on('unhandledRejection', (reason, promise) => {
    console.error('❌ Promise rejeitada não tratada:', reason);
    process.exit(1);
});

startService();

require('http').createServer((request, response) => {
    response.writeHead(rabbitmqService.isConnected ? 200 : 503, {'Content-Type':'application/json'});
    response.end(JSON.stringify({ready:rabbitmqService.isConnected}));
}).listen(config.service.port, '0.0.0.0');
