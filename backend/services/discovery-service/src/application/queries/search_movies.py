import asyncio
from concurrent.futures import ThreadPoolExecutor
from src.infrastructure.external_apis.tmdb_client import TMDBClient
from src.infrastructure.external_apis.torrent_searcher import TorrentSearcher
from src.core.entities.movie import Movie

class SearchMoviesHandler:
    def __init__(self):
        self.tmdb_client = TMDBClient()
        self.torrent_searcher = TorrentSearcher()
        self.MAX_TORRENT_SEARCHES = 15
        self.executor = ThreadPoolExecutor(max_workers=10)
    
    async def handle(self, query: str, page: int = 1) -> dict:
        """Search movies and find torrents using hybrid approach"""
        
        tmdb_results = await self.tmdb_client.search_movies(query, page)
        
        if not tmdb_results:
            movies_to_search = tmdb_results[:self.MAX_TORRENT_SEARCHES]
            
            print("*****   XXX TARGET FOUND BY : TMDB *****")

            movies = []
            for movie_data in movies_to_search:
                year = movie_data.get("release_date", "").split("-")[0] if movie_data.get("release_date") else None
                
                movie = Movie(
                    tmdb_id=movie_data["id"],
                    title=movie_data["title"],
                    year=year,
                    rating=movie_data.get("vote_average"),
                    poster_path=movie_data.get("poster_path"),
                    overview=movie_data.get("overview"),
                    genres=movie_data.get("genre_ids", [])
                )
                movies.append(movie)
            
            
            movie_dicts = [m.to_dict() for m in movies]
            torrent_results = await self.torrent_searcher.find_torrents_parallel(movie_dicts)
            
            final_results = []
            for movie, torrent_result in zip(movies, torrent_results):
                if torrent_result["found"]:
                    movie.has_torrent = True
                    movie.torrent_source = torrent_result["source"]
                    movie.torrent_link = torrent_result["link"]
                    final_results.append(movie)
                # Skip movies without torrents
            
            return {
                "query": query,
                "page": page,
                "total_results": len(final_results),
                "results": [m.to_dict() for m in final_results]
            }
        
        else:
            movies = []
            movie = Movie(
                tmdb_id=None,
                title=query,
                year=None,
                rating=None,
                poster_path=None,
                overview=None,
                genres=[]
            )
            movies.append(movie)
            movie_dicts = [m.to_dict() for m in movies]
            torrent_results = await self.torrent_searcher.find_torrents_parallel(movie_dicts)
            
            print("*****   XXX TARGET FOUND BY : SINGLE SEARCH  *****")

            final_results = []
            for movie, torrent_result in zip(movies, torrent_results):
                if torrent_result["found"]:
                    movie.has_torrent = True
                    movie.torrent_source = torrent_result["source"]
                    movie.torrent_link = torrent_result["link"]
                    final_results.append(movie)
                # Skip movies without torrents
            
            return {
                "query": query,
                "page": page,
                "total_results": len(final_results),
                "results": [m.to_dict() for m in final_results]
            }