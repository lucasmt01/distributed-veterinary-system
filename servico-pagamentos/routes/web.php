<?php

use Illuminate\Support\Facades\Route;

Route::get('/', function () {
    return response()->json(['servico'=>'Pagamentos veterinários simulados','mensagem'=>'API sem interface gráfica. Use a aplicação Clínica Viva.','health'=>'/up']);
});
