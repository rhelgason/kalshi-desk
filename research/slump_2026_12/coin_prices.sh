one(){ curl -sf -m 60 -o "k1/$1-$2.zip" "https://data.binance.vision/data/spot/$3/klines/$1USDT/1m/$1USDT-1m-$2.zip" || { rm -f "k1/$1-$2.zip"; echo miss $1 $2; }; }
export -f one
{ for c in BTC ETH SOL XRP DOGE NEAR BNB ZEC HYPE; do for m in 2026-08 2026-09 2026-10 2026-11; do echo $c $m monthly; done; for d in $(seq -w 1 26); do echo $c 2026-12-$d daily; done; done; } | xargs -P 12 -n 3 bash -c 'one $0 $1 $2'
