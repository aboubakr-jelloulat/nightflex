Use TMDB 

Since you already use TMDB in your project, use the IMDb ID.

TMDB endpoint:

GET https://api.themoviedb.org/3/find/tt0120903?api_key=YOUR_API_KEY&external_source=imdb_id

Response example:

{
  "movie_results": [
    {
      "id": 36657,
      "title": "X-Men",
      "poster_path": "/bRDAc4GogyS9ci3ow7UnInOcriN.jpg"
    }
  ]
}

Then build the poster URL:

https://image.tmdb.org/t/p/w500/bRDAc4GogyS9ci3ow7UnInOcriN.jpg

Result:

https://image.tmdb.org/t/p/w500/{poster_path}