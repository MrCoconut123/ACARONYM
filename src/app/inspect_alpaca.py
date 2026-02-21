import alpaca
print('alpaca package:', getattr(alpaca, '__file__', '<no file>'))
try:
    import alpaca.trading.client as tc
    print('\nTradingClient attrs:')
    print('\n'.join(sorted([a for a in dir(tc) if not a.startswith('_')])))
except Exception as e:
    print('trading client import error', e)
try:
    import alpaca.data as ad
    print('\nData module attrs:')
    print('\n'.join(sorted([a for a in dir(ad) if not a.startswith('_')])))
    try:
        import alpaca.data.live as l
        print('\nData.live attrs:')
        print('\n'.join(sorted([a for a in dir(l) if not a.startswith('_')])))
    except Exception as e:
        print('data.live import error', e)
except Exception as e:
    print('data import error', e)
