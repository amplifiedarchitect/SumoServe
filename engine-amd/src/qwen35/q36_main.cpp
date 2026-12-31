// src/qwen35/q36_main.cpp - sumoserve-q36: the Qwen3.6 engine path on its own (the same entry point `sumoserve` switches
// to for a qwen35moe model).
#include "sumoserve/qwen35/engine.hpp"

int main(int argc, char** argv) { return sumoserve::qwen35::run(argc, argv); }
