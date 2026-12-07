<?php
use Illuminate\Support\Facades\Route;
use App\Http\Controllers\PayloadController;
Route::post('/payloads',[PayloadController::class,'store']);
Route::get('/payloads/{id}',[PayloadController::class,'show']);
Route::post('/payloads/{id}/pay',[PayloadController::class,'pay']);
Route::post('/payloads/by-appointment/{id}/cancel',[PayloadController::class,'cancel']);
