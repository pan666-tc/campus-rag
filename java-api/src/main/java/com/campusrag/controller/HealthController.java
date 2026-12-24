package com.campusrag.controller;

import com.campusrag.result.result;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.util.HashMap;
import java.util.Map;

@RestController
@RequestMapping("/api/health")
public class HealthController {

    @GetMapping
    public result<Map<String, Object>> health() {
        Map<String, Object> data = new HashMap<>();
        data.put("status", "up");
        data.put("service", "campus-rag-java");
        return result.success(data);
    }
}
