#!/bin/sh
set -eu
base=https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/resolve/1110a243fdf4706b3f48f1d95db1a4f5529b4d41
mkdir -p .model/1_Pooling
for file in model.safetensors config.json tokenizer.json tokenizer_config.json vocab.txt special_tokens_map.json modules.json sentence_bert_config.json config_sentence_transformers.json 1_Pooling/config.json; do
    if [ ! -s ".model/$file" ]; then
        curl --retry 4 -fsSL "$base/$file" -o ".model/$file.part"
        mv ".model/$file.part" ".model/$file"
    fi
done
echo '53aa51172d142c89d9012cce15ae4d6cc0ca6895895114379cacb4fab128d9db  .model/model.safetensors' | shasum -a 256 -c -
