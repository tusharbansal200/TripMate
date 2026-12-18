from tools.flight_tool import search_flights
from backend import run_travel_agent
#print(search_flights("Plan a 7 days Japan trip from Bangladesh"))
res = run_travel_agent("Plan a 7 days trip from India to bangladesh including flights, hotels and sightseeing under 2 lakhs", "test_user")
print(res["answer"])

