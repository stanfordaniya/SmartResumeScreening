weigt_used = _normalize_weights_for_available_sections(weights, avaliable)

if not model_rady:
    sec_scores ={
        s: compute_similarity_score(_safe_text(p.get(s,"")), job_description)
        for s in sections
    }

    weightsed_match = sum(
        sec_scores[s] * weiight_used.get(s, 0) for s in sections
    )

    coverage_score = sum(weiight_used.get(s, 0) for s in avaliable)

    overall = round (0.85 * weightsed_match + 0.15 * coverage_score, 4)

    if q.get("extraction_fail"):
        overall =  round (max(0.0, overall - quakity_penalty), 4)