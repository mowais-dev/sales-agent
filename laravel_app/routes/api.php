<?php

use Illuminate\Support\Facades\Route;
use App\Http\Controllers\ApiController;
use App\Http\Controllers\UnansweredQuestionController;

// Dynamic Multi-Bot Engine Endpoints
Route::get('/bots/{bot_code}', [ApiController::class, 'getBotConfig']);
Route::post('/bots/{bot_code}/heartbeat', [ApiController::class, 'botHeartbeat']);
Route::get('/bots/{bot_code}/live', [ApiController::class, 'getBotLiveState']);

// Completed Call Ingestion
Route::post('/calls/transcript', [ApiController::class, 'saveTranscript']);

// Scheduled Callbacks Ingestion (Teams & Local DB)
Route::post('/callbacks', [ApiController::class, 'saveCallback']);
Route::get('/callbacks/{callback}/transcript', [\App\Http\Controllers\CallbackController::class, 'transcript']);

// Ingestion for Unanswered Questions (AI missed FAQ Knowledge Loop)
Route::post('/unanswered-questions', [UnansweredQuestionController::class, 'storeApi']);

// Legacy Edge Agent Endpoints
Route::get('/agent/prompt', [ApiController::class, 'getPrompt']);
Route::get('/prompt', [ApiController::class, 'getPrompt']);
