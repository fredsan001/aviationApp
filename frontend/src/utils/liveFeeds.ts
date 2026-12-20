/** LiveATC.net feeds shown in ATC Live (opened inside the app, on LiveATC's own page). */
export interface LiveFeed {
  id: string;
  icao?: string;        // airport of the ATC trainer: opens the LiveATC search page for it
  name: string;
  location: string;
  frequency: string;
  url: string;
  type: 'tower' | 'approach' | 'center' | 'ground';
}

export const LIVE_FEEDS: LiveFeed[] = [
  {
    id: '1',
    name: 'Los Angeles Tower',
    location: 'LAX, California',
    frequency: '133.900 MHz',
    url: 'https://www.liveatc.net/hlisten.php?mount=klax_twr&icao=klax',
    type: 'tower',
  },
  {
    id: '2',
    name: 'New York Approach',
    location: 'JFK, New York',
    frequency: '127.400 MHz',
    url: 'https://www.liveatc.net/hlisten.php?mount=kjfk_app&icao=kjfk',
    type: 'approach',
  },
  {
    id: '3',
    name: 'Chicago Center',
    location: 'Chicago, Illinois',
    frequency: '128.150 MHz',
    url: 'https://www.liveatc.net/hlisten.php?mount=kord_app_nw&icao=kord',
    type: 'center',
  },
  {
    id: '4',
    name: 'Miami Ground',
    location: 'MIA, Florida',
    frequency: '121.800 MHz',
    url: 'https://www.liveatc.net/hlisten.php?mount=kmia6&icao=kmia',
    type: 'ground',
  },
  {
    id: '5',
    name: 'London Heathrow',
    location: 'LHR, Reino Unido',
    frequency: '118.500 MHz',
    url: 'https://www.liveatc.net/hlisten.php?mount=egll_twr&icao=egll',
    type: 'tower',
  },
  {
    id: '6',
    name: 'Dubai Tower',
    location: 'DXB, UAE',
    frequency: '118.750 MHz',
    url: 'https://www.liveatc.net/hlisten.php?mount=omdb3&icao=omdb',
    type: 'tower',
  },
  {
    id: '7',
    name: 'Atlanta Tower',
    location: 'ATL, Georgia',
    frequency: '119.100 MHz',
    url: 'https://www.liveatc.net/hlisten.php?mount=katl_twr&icao=katl',
    type: 'tower',
  },
  {
    id: '8',
    name: 'JFK Tower',
    location: 'JFK, New York',
    frequency: '119.100 MHz',
    url: 'https://www.liveatc.net/hlisten.php?mount=kjfk_twr&icao=kjfk',
    type: 'tower',
  },
  {
    id: '9',
    name: 'San Francisco Tower',
    location: 'SFO, California',
    frequency: '120.500 MHz',
    url: 'https://www.liveatc.net/hlisten.php?mount=ksfo_twr&icao=ksfo',
    type: 'tower',
  },
  {
    id: '10',
    name: 'Las Vegas Tower',
    location: 'LAS, Nevada',
    frequency: '119.900 MHz',
    url: 'https://www.liveatc.net/hlisten.php?mount=klas_twr&icao=klas',
    type: 'tower',
  },
  {
    id: '11',
    name: 'Boston Approach',
    location: 'BOS, Massachusetts',
    frequency: '120.600 MHz',
    url: 'https://www.liveatc.net/hlisten.php?mount=kbos_app&icao=kbos',
    type: 'approach',
  },
  {
    id: '12',
    name: 'Miami Approach',
    location: 'MIA, Florida',
    frequency: '124.850 MHz',
    url: 'https://www.liveatc.net/hlisten.php?mount=kmia_app&icao=kmia',
    type: 'approach',
  },
  {
    id: '13',
    name: 'Chicago O\'Hare Tower',
    location: 'ORD, Illinois',
    frequency: '120.750 MHz',
    url: 'https://www.liveatc.net/hlisten.php?mount=kord_twr&icao=kord',
    type: 'tower',
  },
  {
    id: '14',
    name: 'LAX Ground',
    location: 'LAX, California',
    frequency: '121.750 MHz',
    url: 'https://www.liveatc.net/hlisten.php?mount=klax_gnd&icao=klax',
    type: 'ground',
  },
  {
    id: '15',
    name: 'Toronto Tower',
    location: 'YYZ, Canadá',
    frequency: '118.700 MHz',
    url: 'https://www.liveatc.net/hlisten.php?mount=cyyz9&icao=cyyz',
    type: 'tower',
  },
  {
    id: '16',
    name: 'Atlanta Approach',
    location: 'ATL, Georgia',
    frequency: '127.900 MHz',
    url: 'https://www.liveatc.net/hlisten.php?mount=katl_app&icao=katl',
    type: 'approach',
  },
];

export const getTypeColor = (type: LiveFeed['type']) => {
  switch (type) {
    case 'tower': return '#4CAF50';
    case 'approach': return '#2196F3';
    case 'center': return '#9C27B0';
    case 'ground': return '#FF9800';
    default: return '#888';
  }
};

export const getTypeLabel = (type: LiveFeed['type']) => {
  switch (type) {
    case 'tower': return 'Tower';
    case 'approach': return 'Approach';
    case 'center': return 'Center';
    case 'ground': return 'Ground';
    default: return type;
  }
};


/** LiveATC search page that lists every feed of an airport (no need to know the feed names). */
export const liveatcSearchUrl = (icao: string) => `https://www.liveatc.net/search/?icao=${icao.toLowerCase()}`;

/** Airports of the ATC trainer as LiveATC entries. */
export const trainerFeeds = (airports: any[]): LiveFeed[] => (airports || []).map((a) => ({
  id: `trainer-${a.icao}`,
  icao: a.icao,
  name: a.name,
  location: `${a.icao} · ${a.towered ? `Clase ${a.class}` : 'No controlado'}`,
  frequency: a.towered ? `Torre ${a.frequencies?.Tower}` : `CTAF ${a.frequencies?.CTAF}`,
  url: liveatcSearchUrl(a.icao),
  type: 'tower' as const,
}));
