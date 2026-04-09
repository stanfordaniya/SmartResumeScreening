for c in candidates:
    score = compute_final_score (c, job_description)

    results.append ({
        "name": c.get("name", "Unknown"),
        "score": score,
    })  
results.sort (key=lambda x: x["score"], reverse=True)

return results[:top_n]
