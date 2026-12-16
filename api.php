<?php
// Terrazas al sol: locales añadidos a mano (los que faltan en OpenStreetMap).
// Se guardan fuera de la carpeta pública, en domains/ketch.es/terrazas_locales.json.
header('Content-Type: application/json; charset=utf-8');
header('Cache-Control: no-store');

// Carpeta privada compartida por todas las direcciones de la herramienta (fuera de la parte pública)
$base = dirname(__DIR__, 2);
if (($k = strpos(__DIR__, '/domains/')) !== false && is_dir(substr(__DIR__, 0, $k) . '/domains/ketch.es')) $base = substr(__DIR__, 0, $k) . '/domains/ketch.es';
$file = $base . '/terrazas_locales.json';

function out($data, $code = 200) {
    http_response_code($code);
    echo json_encode($data, JSON_UNESCAPED_UNICODE);
    exit;
}
function cut($s, $n) {
    return function_exists('mb_substr') ? mb_substr($s, 0, $n, 'UTF-8') : substr($s, 0, $n);
}

$method = $_SERVER['REQUEST_METHOD'] ?? 'GET';
if ($method === 'GET') {
    $list = is_file($file) ? json_decode((string)file_get_contents($file), true) : [];
    out(is_array($list) ? array_values($list) : []);
}
if ($method !== 'POST') {
    out(['error' => 'Método no permitido'], 405);
}

$in = json_decode((string)file_get_contents('php://input'), true);
if (!is_array($in)) {
    out(['error' => 'Datos no válidos'], 400);
}

$fp = fopen($file, 'c+');
if (!$fp) {
    out(['error' => 'No se puede escribir en el servidor'], 500);
}
flock($fp, LOCK_EX);
$list = json_decode((string)stream_get_contents($fp), true);
if (!is_array($list)) {
    $list = [];
}

$result = ['ok' => true];
if (($in['action'] ?? '') === 'delete') {
    $id = (string)($in['id'] ?? '');
    $list = array_values(array_filter($list, function ($v) use ($id) { return ($v['id'] ?? '') !== $id; }));
} else {
    $name = trim(cut(strip_tags((string)($in['name'] ?? '')), 80));
    $lat = (float)($in['lat'] ?? 0);
    $lon = (float)($in['lon'] ?? 0);
    $type = in_array($in['type'] ?? '', ['bar', 'restaurant', 'cafe'], true) ? $in['type'] : 'bar';
    if ($name === '' || $lat < 27 || $lat > 44.5 || $lon < -18.5 || $lon > 5) {
        flock($fp, LOCK_UN);
        fclose($fp);
        out(['error' => 'Falta el nombre o la ubicación no es válida'], 400);
    }
    if (count($list) >= 5000) {
        flock($fp, LOCK_UN);
        fclose($fp);
        out(['error' => 'Se ha alcanzado el máximo de locales'], 400);
    }
    $item = [
        'id' => bin2hex(random_bytes(6)),
        'name' => $name,
        'lat' => round($lat, 6),
        'lon' => round($lon, 6),
        'type' => $type,
        'terr' => !empty($in['terr']),
        'date' => date('Y-m-d'),
    ];
    $list[] = $item;
    $result['item'] = $item;
}

ftruncate($fp, 0);
rewind($fp);
fwrite($fp, json_encode(array_values($list), JSON_UNESCAPED_UNICODE));
fflush($fp);
flock($fp, LOCK_UN);
fclose($fp);
out($result);
